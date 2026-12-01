from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from audit import append_audit
from decide import decide
from models import ApplicantFacts, DocumentExtraction, Verdict


class CheckRequest(BaseModel):
    extractions: list[DocumentExtraction] = Field(default_factory=list)
    facts: ApplicantFacts


app = FastAPI(title="ZeroReject API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/check", response_model=Verdict)
def check_application(request: CheckRequest) -> Verdict:
    verdict = decide(request.extractions, request.facts)
    append_audit(
        step="rule_evaluation",
        summary="Deterministic eligibility rules evaluated.",
        output=[item.model_dump(mode="json") for item in verdict.rule_results],
        rule_ids=[item.rule_id for item in verdict.rule_results],
    )
    append_audit(
        step="crosscheck",
        summary="Cross-document fields compared.",
        output=[item.model_dump(mode="json") for item in verdict.crosschecks],
    )
    append_audit(
        step="decision",
        summary=f"Application evaluated: {verdict.verdict}",
        output=verdict.model_dump(mode="json"),
        rule_ids=[result.rule_id for result in verdict.rule_results],
    )
    return verdict
