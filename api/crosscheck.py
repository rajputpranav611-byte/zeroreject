from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence

from indic_transliteration import sanscript
from rapidfuzz import fuzz

from models import CrosscheckResult, DocumentExtraction, ExtractedField


HONORIFICS = {
    "shri", "shrii", "smt", "sri", "mr", "mrs", "ms", "dr", "bhai", "ben", "kumar",
    "kumari", "શ્રી", "શ્રીમતી", "ભાઈ", "બેન",
}


def _text(value: object) -> str:
    return str(value).strip()


def _normalize_name(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).lower()
    if any("\u0a80" <= char <= "\u0aff" for char in value):
        value = sanscript.transliterate(value, sanscript.GUJARATI, sanscript.ITRANS)
    elif any("\u0900" <= char <= "\u097f" for char in value):
        value = sanscript.transliterate(value, sanscript.DEVANAGARI, sanscript.ITRANS)
    value = re.sub(r"[^\w\s]", " ", value, flags=re.UNICODE)
    tokens = []
    for token in value.split():
        if token in HONORIFICS:
            continue
        if len(token) == 1:
            continue
        token = re.sub(r"(bhai|ben)$", "", token)
        if token:
            tokens.append(token)
    return " ".join(sorted(tokens))


def _name_similarity(left: str, right: str) -> float:
    left_norm, right_norm = _normalize_name(left), _normalize_name(right)
    if not left_norm or not right_norm:
        return 0
    left_tokens, right_tokens = set(left_norm.split()), set(right_norm.split())
    token_score = max(fuzz.token_set_ratio(left_norm, right_norm), fuzz.ratio(left_norm, right_norm))
    token_count_penalty = 100 * min(len(left_tokens), len(right_tokens)) / max(
        len(left_tokens), len(right_tokens)
    )
    return min(token_score, token_count_penalty)


def _field_value(field: ExtractedField | None) -> str | None:
    if field is None or field.value is None:
        return None
    return _text(field.value)


def _classify(field: str, values: Mapping[str, str]) -> CrosscheckResult:
    distinct = list(values.values())
    if len(distinct) < 2:
        return CrosscheckResult(
            field=field, result="INSUFFICIENT_DATA", values=dict(values)
        )
    if field == "name":
        scores = [
            _name_similarity(distinct[left], distinct[right])
            for left in range(len(distinct))
            for right in range(left + 1, len(distinct))
        ]
        score = min(scores)
        result = "MATCH" if score >= 90 else "MINOR_MISMATCH" if score >= 55 else "MAJOR_MISMATCH"
        details = f"Lowest normalized name similarity: {score:.0f}/100"
    else:
        normalized = [value.strip().casefold() for value in distinct]
        result = "MATCH" if len(set(normalized)) == 1 else "MAJOR_MISMATCH"
        details = None if result == "MATCH" else "Values differ across documents"
    return CrosscheckResult(field=field, result=result, values=dict(values), details=details)


def crosscheck_documents(
    extractions: Sequence[DocumentExtraction],
) -> list[CrosscheckResult]:
    extracted: dict[str, dict[str, str]] = {"name": {}, "dob": {}, "gender": {}}
    aliases = {
        "name": (
            "name", "full_name", "applicant_name", "account_holder_name",
            "landowner_name", "owner_name", "farmer_name",
        ),
        "dob": ("dob", "date_of_birth", "birth_date"),
        "gender": ("gender", "sex"),
    }
    for document in extractions:
        for field_name, field_aliases in aliases.items():
            field_value = next(
                (
                    value
                    for alias in field_aliases
                    if (value := _field_value(document.fields.get(alias))) is not None
                ),
                None,
            )
            if field_value is not None:
                extracted[field_name][document.doc_type] = field_value
    return [
        _classify(field, values)
        for field, values in extracted.items()
        if values
    ]
