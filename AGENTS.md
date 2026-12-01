Read and follow PROJECT.md for all work in this repo.
# ZeroReject — Project Context

## What we are building
ZeroReject is an AI pre-checker for CSC (Common Service Centre) operators in Gujarat, India.
It checks a farmer's PM-KISAN application BEFORE submission and returns a verdict:
- READY → all rules pass, documents consistent
- VERIFY_EXTERNALLY → docs fine, but something must be confirmed at bank/portal (NPCI, eKYC)
- FIX → specific fixable issues (e.g., name mismatch between Aadhaar and bank passbook)
- HUMAN → ambiguous/edge case, escalate to an officer with reasons
- INELIGIBLE → clearly excluded under scheme rules, with clause citation
Precedence: INELIGIBLE > HUMAN > FIX > VERIFY_EXTERNALLY > READY.

Hackathon: submissions close 6 Dec 2026. Judges value: working end-to-end loop, measured evidence
(eval set + baseline), messy real input (Gujarati/Hinglish voice, blurry photos), graceful failure
paths, honesty about errors.

## Core architecture principle (NEVER violate)
- The LLM only READS: speech-to-text, document field extraction, fact extraction from speech.
- Deterministic Python code DECIDES: eligibility rules, cross-document checks, verdicts.
- Every verdict lists the rule IDs that fired and their source citation.

## Stack
- Frontend: Next.js (App Router) + TypeScript + Tailwind + shadcn/ui + Motion (framer-motion).
  Animated components from Aceternity UI, Magic UI, React Bits (added in a later phase).
- Backend: Python 3.11+, FastAPI, Pydantic v2, pytest.
- LLM: Google Gemini (Flash tier) for document extraction with structured JSON output.
- STT/TTS: Sarvam AI (Gujarati, Hindi, Hinglish).
- DB/storage: Supabase (Postgres + Storage); SQLite fallback for local dev if keys missing.
- All API keys via .env; never hardcode; provide .env.example.

## Domain: PM-KISAN
Documents: Aadhaar card, bank passbook (first page), Gujarat land record 7/12 (Satbara) and/or 8A,
Farmer ID (AgriStack / Gujarat Farmer Registry) if available.

### Family definition (critical)
A PM-KISAN "family" = husband, wife, and MINOR children (under 18) only.
Exclusions apply ONLY to these members. An adult son/daughter, parent, sibling or other relative
in govt service / paying income tax does NOT exclude the applicant.
Exclusion facts are stored as a list of
{relation: self|spouse|minor_child|adult_child|parent|sibling|other, age, fact_type, value};
the engine filters to self/spouse/minor_child before applying exclusions.
If relation or age is unknown for a flagged person → ASK; never assume excluded.
Key demo case: a plain LLM tends to wrongly exclude; our engine must not.

### Exclusion criteria (family-level as defined above)
institutional landholder; constitutional post holders; current/former ministers, MPs, MLAs,
mayors, district panchayat chairpersons; serving/retired govt officers/employees (except
MTS/Class IV/Group D); pensioners with monthly pension >= Rs 10,000 (same exception);
income tax payer in last assessment year; practising registered professionals
(doctor, engineer, lawyer, CA, architect).

### Land cut-off date 01-02-2019
- Owned on/before cut-off → passes.
- Acquired after cut-off by SUCCESSION due to death of landowner → passes (exception).
  Ask for mutation entry (varsai entry in 7/12) as evidence; if missing → FIX.
- Acquired after cut-off by purchase → INELIGIBLE.
- Gift, partition, unclear mode → HUMAN.

### Farmer ID (Gujarat: mandatory for new registrations)
- New registration without Farmer ID → FIX ("register on Gujarat Farmer Registry at CSC first").
- If present: cross-check its name + survey numbers against 7/12 via mock connector.

### Cross-document consistency
Name, DOB/age, gender across Aadhaar vs bank passbook vs 7/12 vs Farmer ID.
Fuzzy + transliteration-aware matching (Gujarati/English variants, honorifics like Shri/Smt/bhai/ben,
initials, surname-first order like "Patel Rameshbhai K.").
Results: MATCH / MINOR_MISMATCH (FIX) / MAJOR_MISMATCH (HUMAN), showing the differing values.

### Externally-verifiable checks (cannot be seen in documents)
- Aadhaar seeded with bank in NPCI mapper; eKYC status; another family member already registered.
Implemented via api/connectors/ with MockNPCIConnector, MockPMKisanPortalConnector,
MockFarmerRegistryConnector returning realistic fake data, clearly labelled MOCK in UI and audit log.

### Rule citations
Cite "PM-KISAN Operational Guidelines (Revised)" / "PM-KISAN FAQ"; use "[VERIFY: clause ?]" when
the exact clause is unknown. NEVER invent clause numbers.

### Rules are data, not code
api/rules/pm_kisan.yaml, each rule: id, description, check_type, fields, params, source,
on_fail (FIX|HUMAN|INELIGIBLE|VERIFY_EXTERNALLY), on_missing (ASK|HUMAN),
message_en, message_gu, message_hi.

### Expansion (do not build yet; leave TODO + empty route)
"Instalment stopped" diagnosis mode for existing beneficiaries.

## Unhappy paths (must exist)
- Extraction confidence < 0.7 on a required field → ask for re-upload with a tip.
- Required fact missing → generate a specific question.
- LLM/STT failure or timeout → retry once, then save draft, return clear error state.
- Ambiguous → HUMAN with reasons.

## Privacy
- Mask Aadhaar everywhere except last 4 digits (XXXX-XXXX-1234): UI, logs, DB.
- Append-only audit log for every pipeline step (timestamp, step, summary, output, rule ids).
- Uploaded files deletable after check.

## Design system
Dark theme. bg #0B1020, surface #141B2E, border #24304A, primary #6366F1, accent #22D3EE,
ready #10B981, fix #F59E0B, human/reject #F43F5E, verify-externally #38BDF8,
text #E6EAF2, muted #8A94AD. Gradient #6366F1 → #22D3EE.
Fonts (Google, via next/font): Plus Jakarta Sans (UI), Hind Vadodara (Gujarati),
Noto Sans Devanagari (Hindi), JetBrains Mono (codes, scores, audit).
Respect prefers-reduced-motion.

## Repo layout
zeroreject/
  PROJECT.md, CLAUDE.md, .cursorrules, AGENTS.md, README.md, .gitignore
  web/   Next.js app
  api/   FastAPI: main.py, models.py, rules/, crosscheck.py, decide.py, audit.py,
         connectors/, intake/, extract/, evals/, tests/

## Working style
- Build in small phases. After each phase report: file tree, how to run, test results,
  what is stubbed or uncertain.
- Simple readable code, fully typed. pytest for rules, crosscheck, decide.
- Never add features beyond the current phase. Never commit .env.
