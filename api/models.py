from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


DocumentType = Literal["aadhaar", "bank_passbook", "land_7_12", "land_8a", "farmer_id"]
FamilyRelation = Literal[
    "self", "spouse", "minor_child", "adult_child", "parent", "sibling", "other"
]
LandAcquisitionMode = Literal[
    "owned_before_cutoff", "succession", "purchase", "gift", "partition", "unknown"
]
VerdictType = Literal["READY", "VERIFY_EXTERNALLY", "FIX", "HUMAN", "INELIGIBLE"]


class ExtractedField(BaseModel):
    value: str | int | float | bool | None
    confidence: float | None = Field(default=None, ge=0, le=1)


class DocumentExtraction(BaseModel):
    doc_type: DocumentType
    fields: dict[str, ExtractedField] = Field(default_factory=dict)


class FamilyFact(BaseModel):
    relation: FamilyRelation | None = None
    age: int | None = Field(default=None, ge=0, le=130)
    fact_type: str
    value: str | int | float | bool | None


class ApplicantFacts(BaseModel):
    is_new_registration: bool = True
    family_facts: list[FamilyFact] = Field(default_factory=list)
    land_acquired_date: date | None = None
    land_acquisition_mode: LandAcquisitionMode = "unknown"
    has_varsai_entry: bool | None = None
    farmer_id: str | None = None


class CrosscheckResult(BaseModel):
    field: Literal["name", "dob", "gender"]
    result: Literal["MATCH", "MINOR_MISMATCH", "MAJOR_MISMATCH", "INSUFFICIENT_DATA"]
    values: dict[str, str]
    details: str | None = None


class RuleResult(BaseModel):
    rule_id: str
    status: Literal[
        "PASS", "FIX", "HUMAN", "INELIGIBLE", "VERIFY_EXTERNALLY", "ASK"
    ]
    description: str
    source: str
    message_en: str
    message_gu: str
    message_hi: str
    details: str | None = None


class Verdict(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    verdict: VerdictType
    rule_results: list[RuleResult] = Field(default_factory=list)
    questions_to_ask: list[str] = Field(default_factory=list)
    crosschecks: list[CrosscheckResult] = Field(default_factory=list)
    summary: str
