from __future__ import annotations

import json
import sqlite3
from datetime import date

import pytest
from fastapi.testclient import TestClient

from audit import append_audit, mask_aadhaar
from connectors.mock_farmer_registry import MockFarmerRegistryConnector
from connectors.mock_npci import MockNPCIConnector
from connectors.mock_pmkisan_portal import MockPMKisanPortalConnector
from crosscheck import crosscheck_documents
from decide import decide
from models import (
    ApplicantFacts,
    DocumentExtraction,
    ExtractedField,
    FamilyFact,
)
from rules.engine import RuleEngine

from main import app


def _fact(
    relation: str | None,
    age: int | None,
    fact_type: str,
    value: str | int | bool,
) -> FamilyFact:
    return FamilyFact(relation=relation, age=age, fact_type=fact_type, value=value)


def _all_matching_docs() -> list[DocumentExtraction]:
    return [
        DocumentExtraction(
            doc_type=doc_type,
            fields={
                "name": ExtractedField(value="Ramesh Patel", confidence=0.99),
                "dob": ExtractedField(value="1970-01-01", confidence=0.99),
                "gender": ExtractedField(value="male", confidence=0.99),
            },
        )
        for doc_type in ("aadhaar", "bank_passbook", "land_7_12", "farmer_id")
    ]


def _eligible_facts(**overrides: object) -> ApplicantFacts:
    values: dict[str, object] = {
        "is_new_registration": False,
        "land_acquired_date": date(2018, 1, 1),
        "land_acquisition_mode": "owned_before_cutoff",
        "has_varsai_entry": None,
        "farmer_id": "GJ-123",
    }
    values.update(overrides)
    return ApplicantFacts(**values)


def test_adult_son_in_government_job_is_not_excluded() -> None:
    result, _ = RuleEngine().evaluate(
        _eligible_facts(
            family_facts=[_fact("adult_child", 25, "government_employee", True)]
        )
    )
    assert "government_employee" not in [
        item.rule_id for item in result if item.status == "INELIGIBLE"
    ]


def test_wife_income_tax_payer_is_ineligible() -> None:
    verdict = decide(
        [],
        _eligible_facts(
            family_facts=[_fact("spouse", 40, "income_tax_payer", True)]
        ),
    )
    assert verdict.verdict == "INELIGIBLE"
    assert "income_tax_payer" in [item.rule_id for item in verdict.rule_results]


@pytest.mark.parametrize(
    ("relation", "age"),
    [(None, 42), ("spouse", None)],
)
def test_flagged_person_without_relation_or_age_prompts(
    relation: str | None, age: int | None
) -> None:
    verdict = decide(
        [],
        _eligible_facts(family_facts=[_fact(relation, age, "income_tax_payer", True)]),
    )
    assert verdict.verdict == "VERIFY_EXTERNALLY"
    assert any("relation" in question and "age" in question for question in verdict.questions_to_ask)


def test_succession_after_cutoff_with_varsai_passes() -> None:
    result, _ = RuleEngine().evaluate(
        _eligible_facts(
            land_acquired_date=date(2020, 3, 1),
            land_acquisition_mode="succession",
            has_varsai_entry=True,
        )
    )
    land_rule = next(item for item in result if item.rule_id == "land_acquisition_cutoff")
    assert land_rule.status == "PASS"


def test_succession_after_cutoff_without_varsai_is_fix() -> None:
    result, questions = RuleEngine().evaluate(
        _eligible_facts(
            land_acquired_date=date(2020, 3, 1),
            land_acquisition_mode="succession",
            has_varsai_entry=False,
        )
    )
    land_rule = next(item for item in result if item.rule_id == "land_acquisition_cutoff")
    assert land_rule.status == "FIX"
    assert any("varsai" in question for question in questions)


def test_purchase_after_cutoff_is_ineligible() -> None:
    verdict = decide(
        [],
        _eligible_facts(
            land_acquired_date=date(2020, 3, 1),
            land_acquisition_mode="purchase",
        ),
    )
    assert verdict.verdict == "INELIGIBLE"


def test_gift_is_human_review() -> None:
    verdict = decide(
        [],
        _eligible_facts(
            land_acquired_date=date(2020, 3, 1),
            land_acquisition_mode="gift",
        ),
    )
    assert verdict.verdict == "HUMAN"


def test_new_registration_without_farmer_id_needs_fix() -> None:
    verdict = decide(
        [],
        _eligible_facts(is_new_registration=True, farmer_id=None),
    )
    assert verdict.verdict == "FIX"
    assert "farmer_id_required" in [item.rule_id for item in verdict.rule_results]


def test_patels_name_variant_is_minor_mismatch() -> None:
    documents = [
        DocumentExtraction(
            doc_type="aadhaar",
            fields={"name": ExtractedField(value="Patel Rameshbhai K.")},
        ),
        DocumentExtraction(
            doc_type="bank_passbook",
            fields={"name": ExtractedField(value="Ramesh Kantilal Patel")},
        ),
    ]
    name = next(item for item in crosscheck_documents(documents) if item.field == "name")
    assert name.result == "MINOR_MISMATCH"


def test_completely_different_names_are_major_mismatch() -> None:
    documents = [
        DocumentExtraction(
            doc_type="aadhaar", fields={"name": ExtractedField(value="Ramesh Patel")}
        ),
        DocumentExtraction(
            doc_type="bank_passbook", fields={"name": ExtractedField(value="Asha Shah")}
        ),
    ]
    name = next(item for item in crosscheck_documents(documents) if item.field == "name")
    assert name.result == "MAJOR_MISMATCH"


def test_matching_documents_with_unknown_npci_require_external_check() -> None:
    verdict = decide(_all_matching_docs(), _eligible_facts())
    assert verdict.verdict == "VERIFY_EXTERNALLY"
    assert "external_verification" in [item.rule_id for item in verdict.rule_results]


def test_aadhaar_number_is_masked_in_audit_log(tmp_path) -> None:
    db_path = tmp_path / "audit.sqlite3"
    append_audit(
        "extract",
        "Processed Aadhaar 1234 5678 9012",
        {"aadhaar_number": "123456789012"},
        db_path=db_path,
    )
    with sqlite3.connect(db_path) as connection:
        summary, output = connection.execute(
            "SELECT summary, output_json FROM audit_log"
        ).fetchone()
    assert "1234 5678 9012" not in summary
    assert "123456789012" not in output
    assert "XXXX-XXXX-9012" in output
    assert mask_aadhaar("1234-5678-9012") == "XXXX-XXXX-9012"


def test_audit_log_rejects_update_and_delete(tmp_path) -> None:
    db_path = tmp_path / "audit.sqlite3"
    append_audit("test", "first", {}, db_path=db_path)
    with sqlite3.connect(db_path) as connection:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute("UPDATE audit_log SET summary = 'changed' WHERE id = 1")
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute("DELETE FROM audit_log WHERE id = 1")


def test_nonfamily_parent_taxpayer_does_not_exclude() -> None:
    verdict = decide(
        [],
        _eligible_facts(
            family_facts=[_fact("parent", 70, "income_tax_payer", True)]
        ),
    )
    assert verdict.verdict == "VERIFY_EXTERNALLY"
    assert "income_tax_payer" not in [
        item.rule_id for item in verdict.rule_results if item.status == "INELIGIBLE"
    ]


def test_group_d_government_employee_is_exempt() -> None:
    result, _ = RuleEngine().evaluate(
        _eligible_facts(
            family_facts=[_fact("self", 40, "government_employee", "Group D")]
        )
    )
    assert next(item for item in result if item.rule_id == "government_employee").status == "PASS"


@pytest.mark.parametrize(
    ("amount", "expected"),
    [(9999, "PASS"), (10000, "INELIGIBLE"), ("10,000 Group D", "PASS")],
)
def test_pension_threshold(amount: int | str, expected: str) -> None:
    result, _ = RuleEngine().evaluate(
        _eligible_facts(family_facts=[_fact("self", 60, "pensioner", amount)])
    )
    assert next(item for item in result if item.rule_id == "pensioner_10000").status == expected


def test_land_owned_on_cutoff_passes() -> None:
    result, _ = RuleEngine().evaluate(
        _eligible_facts(
            land_acquired_date=date(2019, 2, 1),
            land_acquisition_mode="owned_before_cutoff",
        )
    )
    assert next(item for item in result if item.rule_id == "land_acquisition_cutoff").status == "PASS"


def test_purchase_before_cutoff_passes() -> None:
    result, _ = RuleEngine().evaluate(
        _eligible_facts(
            land_acquired_date=date(2018, 12, 31),
            land_acquisition_mode="purchase",
        )
    )
    assert next(item for item in result if item.rule_id == "land_acquisition_cutoff").status == "PASS"


def test_partition_requires_human_review() -> None:
    verdict = decide(
        [],
        _eligible_facts(
            land_acquired_date=date(2020, 3, 1),
            land_acquisition_mode="partition",
        ),
    )
    assert verdict.verdict == "HUMAN"


def test_existing_registration_does_not_require_farmer_id() -> None:
    result, _ = RuleEngine().evaluate(
        _eligible_facts(is_new_registration=False, farmer_id=None)
    )
    assert next(item for item in result if item.rule_id == "farmer_id_required").status == "PASS"


def test_missing_land_acquisition_date_asks_question() -> None:
    verdict = decide([], _eligible_facts(land_acquired_date=None))
    assert any("When was the land acquired" in question for question in verdict.questions_to_ask)


def test_low_confidence_required_field_prompts_reupload() -> None:
    documents = [
        DocumentExtraction(
            doc_type="aadhaar",
            fields={"name": ExtractedField(value="Ramesh Patel", confidence=0.4)},
        )
    ]
    verdict = decide(documents, _eligible_facts())
    assert any("re-upload" in question for question in verdict.questions_to_ask)


def test_missing_required_extraction_field_prompts_question() -> None:
    documents = [DocumentExtraction(doc_type="aadhaar", fields={})]
    verdict = decide(documents, _eligible_facts())
    assert any("required name was not extracted" in question for question in verdict.questions_to_ask)


def test_gujarati_and_english_name_use_transliteration() -> None:
    documents = [
        DocumentExtraction(
            doc_type="aadhaar",
            fields={"name": ExtractedField(value="રમેશ પટેલ")},
        ),
        DocumentExtraction(
            doc_type="bank_passbook",
            fields={"name": ExtractedField(value="Ramesh Patel")},
        ),
    ]
    name = next(item for item in crosscheck_documents(documents) if item.field == "name")
    assert name.result != "MAJOR_MISMATCH"


def test_gender_conflict_escalates_to_human() -> None:
    docs = _all_matching_docs()
    docs[1].fields["gender"] = ExtractedField(value="female")
    verdict = decide(docs, _eligible_facts())
    assert verdict.verdict == "HUMAN"
    assert any(item.rule_id == "gender_consistency" for item in verdict.rule_results)


def test_minor_name_mismatch_requires_fix() -> None:
    docs = _all_matching_docs()
    docs[1].fields["name"] = ExtractedField(value="Ramesh Kantilal Patel")
    verdict = decide(docs, _eligible_facts())
    assert verdict.verdict == "FIX"


def test_mock_connectors_are_explicitly_labelled() -> None:
    results = [
        MockNPCIConnector().check("9012"),
        MockPMKisanPortalConnector().check("Ramesh Patel"),
        MockFarmerRegistryConnector().check("GJ-123"),
    ]
    assert all(result.source == "MOCK" and result.status == "UNKNOWN" for result in results)


def test_audit_output_is_valid_json(tmp_path) -> None:
    db_path = tmp_path / "audit.sqlite3"
    append_audit("check", "done", {"verdict": "READY"}, db_path=db_path)
    with sqlite3.connect(db_path) as connection:
        output = connection.execute("SELECT output_json FROM audit_log").fetchone()[0]
    assert json.loads(output) == {"verdict": "READY"}


def test_health_endpoint() -> None:
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_check_endpoint_returns_verdict_and_records_steps(monkeypatch) -> None:
    recorded_steps: list[str] = []
    monkeypatch.setattr(
        "main.append_audit",
        lambda step, **kwargs: recorded_steps.append(step),
    )
    response = TestClient(app).post(
        "/check",
        json={
            "extractions": [],
            "facts": {
                "is_new_registration": False,
                "family_facts": [],
                "land_acquired_date": "2018-01-01",
                "land_acquisition_mode": "owned_before_cutoff",
                "has_varsai_entry": None,
                "farmer_id": "GJ-123",
            },
        },
    )
    assert response.status_code == 200
    assert response.json()["verdict"] == "VERIFY_EXTERNALLY"
    assert recorded_steps == ["rule_evaluation", "crosscheck", "decision"]


def test_cors_allows_local_web_origin() -> None:
    response = TestClient(app).options(
        "/check",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
