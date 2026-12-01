from __future__ import annotations

from datetime import date
import re
from pathlib import Path
from typing import Any

import yaml

from models import ApplicantFacts, FamilyFact, RuleResult


RULES_PATH = Path(__file__).with_name("pm_kisan.yaml")
CUTOFF_DATE = date(2019, 2, 1)
FAMILY_RELATIONS = {"self", "spouse", "minor_child"}
CLASS_EXCEPTIONS = ("mts", "class iv", "group d")


def load_rules() -> list[dict[str, Any]]:
    with RULES_PATH.open(encoding="utf-8") as rules_file:
        rules = yaml.safe_load(rules_file)
    if not isinstance(rules, list):
        raise ValueError(f"Expected a list of rules in {RULES_PATH}")
    return rules


class RuleEngine:
    def __init__(self) -> None:
        self.rules = load_rules()

    @staticmethod
    def _is_flagged(value: Any) -> bool:
        if isinstance(value, str):
            return value.strip().lower() not in {"", "false", "no", "none", "unknown"}
        return value is not None and value is not False and value != 0

    @staticmethod
    def _family_fact(fact: FamilyFact) -> bool:
        if fact.relation not in FAMILY_RELATIONS or fact.age is None:
            return False
        if fact.relation == "minor_child":
            return fact.age is not None and fact.age < 18
        return True

    @staticmethod
    def _has_class_exception(value: Any) -> bool:
        text = str(value).strip().lower()
        return any(exception in text for exception in CLASS_EXCEPTIONS)

    @staticmethod
    def _pension_details(value: Any) -> tuple[float | None, bool]:
        if isinstance(value, bool):
            return None, False
        if isinstance(value, (int, float)):
            return float(value), False
        text = str(value).strip()
        match = re.search(r"\d[\d,]*(?:\.\d+)?", text)
        amount = float(match.group(0).replace(",", "")) if match else None
        return amount, RuleEngine._has_class_exception(text)

    def evaluate(self, facts: ApplicantFacts) -> tuple[list[RuleResult], list[str]]:
        results: list[RuleResult] = []
        questions: list[str] = []
        rules_by_id = {rule["id"]: rule for rule in self.rules}

        def append(rule_id: str, status: str, details: str | None = None) -> None:
            rule = rules_by_id[rule_id]
            results.append(
                RuleResult(
                    rule_id=rule_id,
                    status=status,  # type: ignore[arg-type]
                    description=rule["description"],
                    source=rule["source"],
                    message_en=rule["message_en"],
                    message_gu=rule["message_gu"],
                    message_hi=rule["message_hi"],
                    details=details,
                )
            )

        unknown_people = [
            fact for fact in facts.family_facts
            if self._is_flagged(fact.value) and (fact.relation is None or fact.age is None)
        ]
        if unknown_people:
            append("family_membership_unknown", "ASK")
            questions.append(
                "For each flagged person, what is their relation to the applicant and their age?"
            )
        else:
            append("family_membership_unknown", "PASS")

        for rule in self.rules:
            rule_id = rule["id"]
            params = rule.get("params", {})
            fact_types = params.get("fact_types", [params.get("fact_type")])
            if rule["check_type"] == "exclusion":
                matching = [
                    fact for fact in facts.family_facts
                    if fact.fact_type in fact_types and self._family_fact(fact)
                    and self._is_flagged(fact.value)
                ]
                if "government_employee" in fact_types:
                    matching = [
                        fact for fact in matching
                        if not self._has_class_exception(fact.value)
                    ]
                if matching:
                    append(
                        rule_id,
                        "INELIGIBLE",
                        f"Flagged {matching[0].fact_type} in PM-KISAN family",
                    )
                else:
                    append(rule_id, "PASS")
            elif rule["check_type"] == "pension_exclusion":
                pension_facts = [
                    fact for fact in facts.family_facts
                    if fact.fact_type == "pensioner" and self._family_fact(fact)
                ]
                excluded = [
                    fact for fact in pension_facts
                    if (details := self._pension_details(fact.value))[0] is not None
                    and details[0] >= 10000
                    and not details[1]
                ]
                if excluded:
                    append(rule_id, "INELIGIBLE", "Monthly pension is at least Rs 10,000")
                elif any(
                    self._is_flagged(fact.value)
                    and self._pension_details(fact.value)[0] is None
                    for fact in pension_facts
                ):
                    append(rule_id, "ASK")
                    questions.append("What is the family member's monthly pension amount?")
                else:
                    append(rule_id, "PASS")
            elif rule["check_type"] == "land_cutoff":
                mode = facts.land_acquisition_mode
                acquired = facts.land_acquired_date
                if mode == "unknown" or acquired is None:
                    append(rule_id, "ASK")
                    questions.append(
                        "When was the land acquired and was it owned, inherited, purchased, gifted, or partitioned?"
                    )
                elif mode == "owned_before_cutoff":
                    if acquired <= CUTOFF_DATE:
                        append(rule_id, "PASS")
                    else:
                        append(rule_id, "HUMAN", "Owned land date is after 2019-02-01")
                elif mode == "succession":
                    if acquired <= CUTOFF_DATE:
                        append(rule_id, "PASS")
                    elif facts.has_varsai_entry is True:
                        append(rule_id, "PASS", "Post-cutoff succession with varsai entry")
                    elif facts.has_varsai_entry is False:
                        append(rule_id, "FIX", "Provide the varsai mutation entry")
                        questions.append("Can you provide the varsai mutation entry from the 7/12 record?")
                    else:
                        append(rule_id, "ASK")
                        questions.append("Is the varsai mutation entry available in the 7/12 record?")
                elif mode == "purchase" and acquired > CUTOFF_DATE:
                    append(rule_id, "INELIGIBLE", "Land was purchased after 2019-02-01")
                elif mode == "purchase":
                    append(rule_id, "PASS")
                elif mode in {"gift", "partition"}:
                    append(rule_id, "HUMAN", f"Land acquisition mode is {mode}")
                else:
                    append(rule_id, "HUMAN", "Land acquisition mode is unclear")
            elif rule["check_type"] == "farmer_id":
                if not facts.is_new_registration:
                    append(rule_id, "PASS")
                elif facts.farmer_id:
                    append(rule_id, "PASS")
                else:
                    append(rule_id, "FIX")
                    questions.append("What is the applicant's Gujarat Farmer ID?")
            elif rule["check_type"] == "external_checks":
                append(rule_id, "VERIFY_EXTERNALLY", "Mock connectors cannot verify official records")
            elif rule["check_type"] not in {"family_filter", "crosscheck"}:
                raise ValueError(f"Unsupported rule check_type: {rule['check_type']}")

        return results, list(dict.fromkeys(questions))
