from __future__ import annotations

from collections.abc import Sequence

from connectors.mock_farmer_registry import MockFarmerRegistryConnector
from connectors.mock_npci import MockNPCIConnector
from connectors.mock_pmkisan_portal import MockPMKisanPortalConnector
from crosscheck import crosscheck_documents
from models import (
    ApplicantFacts,
    CrosscheckResult,
    DocumentExtraction,
    RuleResult,
    Verdict,
)
from rules.engine import RuleEngine


PRECEDENCE = {
    "INELIGIBLE": 0,
    "HUMAN": 1,
    "FIX": 2,
    "VERIFY_EXTERNALLY": 3,
    "READY": 4,
}


def _crosscheck_rule(result: CrosscheckResult, engine: RuleEngine) -> RuleResult | None:
    if result.result == "INSUFFICIENT_DATA":
        return None
    status_by_result = {
        "MATCH": "PASS",
        "MINOR_MISMATCH": "FIX",
        "MAJOR_MISMATCH": "HUMAN",
    }
    rule = next(
        (
            item for item in engine.rules
            if item.get("params", {}).get("field") == result.field
        ),
        None,
    )
    if rule is None:
        raise ValueError(f"No configured crosscheck rule for field {result.field}")
    return RuleResult(
        rule_id=rule["id"],
        status=status_by_result[result.result],  # type: ignore[arg-type]
        description=rule["description"],
        source=rule["source"],
        message_en=rule["message_en"],
        message_gu=rule["message_gu"],
        message_hi=rule["message_hi"],
        details=result.details,
    )


def decide(
    extractions: Sequence[DocumentExtraction],
    facts: ApplicantFacts,
) -> Verdict:
    engine = RuleEngine()
    rule_results, questions = engine.evaluate(facts)
    crosschecks = crosscheck_documents(extractions)
    for result in crosschecks:
        rule_result = _crosscheck_rule(result, engine)
        if rule_result is not None:
            rule_results.append(rule_result)

    required_fields = {
        "aadhaar": ("name", "dob", "gender", "aadhaar_number"),
        "bank_passbook": ("name",),
        "land_7_12": ("name",),
        "land_8a": ("name",),
        "farmer_id": ("name",),
    }
    for document in extractions:
        for field in required_fields[document.doc_type]:
            extracted = document.fields.get(field)
            if extracted is None or extracted.value is None:
                questions.append(
                    f"Please provide the {document.doc_type.replace('_', ' ')}; "
                    f"the required {field.replace('_', ' ')} was not extracted."
                )
            elif extracted.confidence is None or extracted.confidence < 0.7:
                questions.append(
                    f"Please re-upload the {document.doc_type.replace('_', ' ')}; "
                    f"the {field.replace('_', ' ')} could not be read clearly."
                )

    npci_result = MockNPCIConnector().check(None)
    portal_result = MockPMKisanPortalConnector().check(None)
    registry_result = MockFarmerRegistryConnector().check(facts.farmer_id)
    for result in rule_results:
        if result.rule_id == "external_verification":
            result.details = "; ".join(
                item.details for item in (npci_result, portal_result, registry_result)
            )

    failures = [
        result.status for result in rule_results
        if result.status in PRECEDENCE and result.status != "READY"
    ]
    verdict = min(failures, key=PRECEDENCE.get) if failures else "READY"
    summaries = {
        "READY": "All evaluated checks passed.",
        "VERIFY_EXTERNALLY": "Documents appear consistent; confirm external records.",
        "FIX": "Correct the listed issues before submission.",
        "HUMAN": "An officer should review the ambiguous or conflicting information.",
        "INELIGIBLE": "A listed PM-KISAN exclusion was identified.",
    }
    return Verdict(
        verdict=verdict,  # type: ignore[arg-type]
        rule_results=rule_results,
        questions_to_ask=list(dict.fromkeys(questions)),
        crosschecks=crosschecks,
        summary=summaries[verdict],
    )
