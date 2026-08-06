# Government Scheme Eligibility Assistant — Design

**Date:** 2026-08-06
**Status:** Approved, pending implementation plan
**Context:** Final-year AI project. Solo developer, one semester.

---

## 1. Problem

India runs hundreds of welfare schemes across many ministries. Eligibility criteria are
buried in prose across scattered portals and PDFs, written in bureaucratic English, and
expressed as compound conditions — income caps combined with land thresholds, category
carve-outs, occupation requirements. People who qualify frequently do not know they
qualify.

A plain retrieval-augmented chatbot does not solve this. Two failures make it unsuitable:

1. **Numeric criteria.** Language models are unreliable at threshold comparisons.
   "Cultivable land up to 2 hectares" against a 2.4-hectare holding is a comparison the
   model must get right every time, and does not.
2. **Missing information.** A user's opening message never contains every field
   eligibility depends on. A retrieval system answers from what it was given; it does not
   know what it still needs to ask.

## 2. Goals

- Accept a free-text description of the user's situation in Hindi or English.
- Ask a small number of targeted follow-up questions to fill only the gaps that matter.
- Return the schemes the user is eligible for, each with the reason, the documents
  required, and a link to the official application portal.
- Make every eligibility claim traceable to a sentence in an official source document.
- Run within a free LLM API tier and on CPU-only hosting.

## 3. Non-goals

Explicitly out of scope. These are decisions, not omissions:

- **No user accounts or authentication.** See §10.
- **No state-government schemes.** Central schemes only.
- **No application submission.** Output is a checklist and an official link.
- **No voice interface, no mobile app.**
- **No model fine-tuning.** Off-the-shelf models throughout.
- **No scheme-update monitoring.** The corpus is a point-in-time snapshot.

## 4. Constraints

| Constraint | Consequence |
|---|---|
| Solo developer, one semester | Corpus capped at 25 curated schemes (§7) |
| Free LLM API tier only | LLM calls bounded per conversation, not per scheme |
| Colab/Kaggle GPU, ephemeral | GPU work is offline-only; it cannot serve traffic |
| CPU-only hosting | Embeddings must run on CPU at query time |

The free-tier constraint drives the central architectural decision: expensive work
happens offline and is committed as artifacts, and serving is nearly token-free.

## 5. Architecture

```
OFFLINE (Colab/Kaggle GPU — run once, committed as artifacts)
┌────────────────────────────────────────────────────────────┐
│  scheme sources (PDF/HTML)                                 │
│         │                                                  │
│         ├──▶ text extraction + chunking                    │
│         │                                                  │
│         ├──▶ rule extraction (LLM → typed JSON)            │
│         │      └─▶ human review ──▶ verified: true         │
│         │                                                  │
│         └──▶ multilingual embeddings (BGE-M3)              │
└────────────────────────────────┬───────────────────────────┘
                                 ▼
                    rules/*.json  +  chroma index
                                 │
SERVING (CPU only)                                           
┌────────────────────────────────┼───────────────────────────┐
│  React frontend ──▶ FastAPI ──▶ LangGraph agent            │
│                                     │                      │
│                                     ├─▶ retriever (Chroma) │
│                                     ├─▶ rules engine (pure │
│                                     │     Python, 0 tokens)│
│                                     └─▶ Gemini free tier   │
│                                          (intake + clauses │
│                                           + final wording) │
│                       SQLite checkpointer (resumable convos)│
└────────────────────────────────────────────────────────────┘
```

### Agent graph

```
START → intake (free text → profile fields, detect language)
      → retrieve candidate schemes (cross-lingual + metadata filter)
      → evaluate rules engine
           ├─ NEED_INFO ─▶ pick highest-information-gain missing field
           │                 └─▶ interrupt() ─▶ user answers ─▶ re-evaluate ↺
           └─ resolved ─▶ LLM fallback on unstructured clauses
      → rank + build checklist
      → render in user's language
END
```

LangGraph is used for its interrupt-and-resume support. The clarification loop is a
genuine cycle with persisted state between turns, which a linear chain cannot express.

### Token budget per conversation

Roughly three LLM calls total: one for intake parsing, one for unstructured-clause
evaluation (batched across surviving schemes), one for final rendering. Eligibility
evaluation itself consumes zero tokens. This is what keeps a live demo inside a free tier.

## 6. Data model

### User profile

Built up progressively across the conversation. All fields start `None`.

```python
age: int | None
gender: "male" | "female" | "other" | None
state: str | None
residence: "rural" | "urban" | None
category: "general" | "obc" | "sc" | "st" | "ews" | None
annual_household_income: int | None        # rupees
occupation: str | None                     # farmer, student, salaried, ...
land_holding_ha: float | None
education_level: str | None
family_size: int | None
ration_card: "apl" | "bpl" | "antyodaya" | "none" | None
disability_pct: int | None
is_income_tax_payer: bool | None
is_government_employee: bool | None
```

Aadhaar and bank-account status are deliberately absent. They gate *applying*, not
*eligibility*, and belong in the output checklist.

### Scheme record

```json
{
  "scheme_id": "pm-kisan",
  "name": {"en": "PM-KISAN", "hi": "पीएम-किसान"},
  "ministry": "Agriculture & Farmers Welfare",
  "benefit": "₹6,000/year in three instalments",
  "verified": true,
  "source_url": "https://pmkisan.gov.in/...",
  "rules": [
    {"field": "occupation", "op": "in", "value": ["farmer"],
     "source_quote": "All landholding farmer families..."},
    {"field": "land_holding_ha", "op": "<=", "value": 2.0,
     "source_quote": "...cultivable land up to 2 hectares"},
    {"field": "is_income_tax_payer", "op": "==", "value": false,
     "source_quote": "Persons who paid income tax in the last assessment year are excluded"}
  ],
  "unstructured_clauses": ["Institutional landholders are excluded"],
  "documents_required": ["Aadhaar", "land records", "bank passbook"],
  "apply_url": "https://pmkisan.gov.in/registration"
}
```

Every rule carries a `source_quote`. No eligibility claim reaches the user without a
sentence from an official document behind it.

Supported operators: `==`, `!=`, `<`, `<=`, `>`, `>=`, `in`, `not_in`.

## 7. Corpus

25 curated central schemes, selected to span distinct rule shapes — income caps, land
thresholds, age bands, category-based eligibility, occupation requirements, gender-based
criteria — so the engine is exercised across its operator surface rather than testing one
pattern 25 times.

The 25 schemes. A scheme may be substituted during implementation if its official
source documentation proves too thin to extract verifiable rules from; the replacement
must preserve the rule-shape coverage above.

PM-KISAN · Ayushman Bharat PM-JAY · PMAY-Gramin · PMAY-Urban · PM Ujjwala Yojana ·
Sukanya Samriddhi Yojana · Atal Pension Yojana · PM Jan Dhan Yojana · PM Mudra Yojana ·
Stand-Up India · PM SVANidhi · PM Vishwakarma · PM Fasal Bima Yojana · Kisan Credit Card ·
PM Matru Vandana Yojana · IGNOAPS (old-age pension) · IGNWPS (widow pension) ·
IGNDPS (disability pension) · MGNREGA · DDU-GKY · PM Kaushal Vikas Yojana ·
Post-Matric Scholarship (SC) · Pre-Matric Scholarship (OBC) · AICTE Pragati Scholarship ·
National Means-cum-Merit Scholarship

### Two-tier corpus

- **Verified tier** (`verified: true`) — the 25 curated schemes. Rules extracted by LLM,
  then reviewed by hand against the source document.
- **Unverified tier** (`verified: false`) — schemes pulled by the optional scraper (§11).
  Same engine, but results are presented with a visible caveat.

Provenance travels with the result. The system is explicit about confidence rather than
presenting all schemes as equally trustworthy.

## 8. Rules engine

Three-valued evaluation. Each rule resolves to:

| Outcome | Meaning |
|---|---|
| `TRUE` | profile satisfies the rule |
| `FALSE` | profile violates the rule |
| `UNKNOWN` | the required profile field is still `None` |

Scheme verdicts follow:

- Any `FALSE` → **`NOT_ELIGIBLE`**, short-circuited, reported with the failing rule.
- No `FALSE`, some `UNKNOWN` → **`NEED_INFO`**, carrying the set of unknown fields.
- All `TRUE` → run the LLM clause check → **`ELIGIBLE`** or **`NEEDS_VERIFICATION`**.

The short-circuit is load-bearing. A scheme already ruled out contributes no questions,
so the pool of unknown fields shrinks quickly as the conversation proceeds.

### Question selection

Among schemes still in `NEED_INFO`, the agent asks about the field appearing in the most
unresolved schemes, breaking ties toward fields that are easier for a user to answer
(age before exact household income). This is a few lines of code with a clear
justification, and its effect is directly measurable — see §9, item 5.

## 9. Evaluation

| # | What | Method | LLM cost |
|---|---|---|---|
| 1 | Rules engine correctness | ~100 hand-written `profile → verdict` unit tests | none |
| 2 | Rule extraction accuracy | LLM-extracted rules vs hand-verified gold; precision/recall per field | none |
| 3 | End-to-end eligibility | 50–80 synthetic personas with known-correct scheme lists; precision/recall/F1 | moderate |
| 4 | Cross-lingual retrieval | Same personas in Hindi and English; recall@k; the gap is the multilingual result | moderate |
| 5 | Clarification efficiency | Mean questions to verdict vs an "ask every field" baseline | none |
| 6 | Baseline comparison | Naive RAG (LLM over retrieved prose) vs hybrid, same personas | moderate |

Items 1, 2 and 5 require no LLM calls. Items 3, 4 and 6 are a few hundred calls each and
should cache results so reruns are free.

**Known limitation.** The synthetic personas are author-written and may encode the same
assumptions as the rules, inflating scores. Sourcing a subset from published scheme FAQs
or documented case studies mitigates this. The limitation is to be stated in the report
regardless.

## 10. Privacy and safety

The system collects caste category, household income, and disability status — among the
most sensitive personal data there is. Design response:

- **No accounts, no server-side profile storage.** State lives only in an ephemeral
  LangGraph conversation thread that expires.
- **No analytics over profile fields.**
- **Visible disclaimer** that output is informational and not an official government
  determination, with a link to the official portal for verification.

This is the correct ethical position, and it removes an authentication subsystem from
the workload.

## 11. Scope

**MVP — must ship**

- 25 curated schemes with hand-verified rules
- Colab ingestion and rule-extraction notebook
- Multilingual embeddings indexed in Chroma
- Three-valued rules engine with information-gain question selection
- LangGraph agent with interrupt/resume clarification loop
- FastAPI backend with SQLite checkpointing
- Minimal React chat UI, Hindi and English
- Evaluation items 1, 2, 3, 5

**Phase 2 — if time allows**

- Cross-lingual retrieval evaluation (item 4)
- Naive-RAG baseline comparison (item 6)
- Live deployment

**Stretch — allowed not to happen**

- Broad `myscheme.gov.in` scraper and the unverified tier
- PDF export of the eligibility checklist

If the scraper slips, the project is still complete as specified.

## 12. Stack

| Layer | Choice | Rationale |
|---|---|---|
| Orchestration | LangGraph | Interrupt/resume for the clarification cycle |
| LLM | Gemini Flash free tier | Generous free quota, strong Hindi support |
| Embeddings | BGE-M3 | Multilingual, cross-lingual retrieval, CPU-viable |
| Vector store | Chroma | Local, file-based, no hosting cost |
| Backend | FastAPI + SQLite | Matches existing project patterns |
| Frontend | React + Vite | Matches existing project patterns |
| Offline compute | Colab/Kaggle | Free GPU for embedding and extraction passes |

## 13. Risks

| Risk | Mitigation |
|---|---|
| Scheme curation eats the semester | Capped at 25; scraper is stretch, not MVP |
| Free-tier rate limits during demo | Bounded calls per conversation; cache evaluation runs |
| Rule schema cannot express some criteria | `unstructured_clauses` with LLM fallback absorbs the residual |
| Source documents change mid-project | Corpus is an explicit point-in-time snapshot (§3) |
| Hindi retrieval underperforms | Measured directly by evaluation item 4; failure is a reportable result |
