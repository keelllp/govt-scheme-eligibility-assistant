"""LLM extraction of scheme rules, gated on quote grounding.

The model proposes rules with the sentence that justifies each one. Any
rule whose sentence is not verbatim in the document is sent back once
with the offending quotes named, then dropped if it comes back wrong
again. Nothing ungrounded ever reaches a human reviewer.

A malformed rule is dropped rather than raised: one bad field name from
the model must not discard an otherwise good extraction.
"""

import json
import os
from typing import Any

from pydantic import BaseModel, ValidationError

from scheme_assistant.ingest.fetch import Document
from scheme_assistant.ingest.grounding import is_grounded
from scheme_assistant.models.consistency import unsatisfiable_fields
from scheme_assistant.models.profile import UserProfile
from scheme_assistant.models.scheme import Rule, Scheme
from scheme_assistant.models.vocabulary import EDUCATION_LEVELS, OCCUPATIONS

EXTRACTION_PROMPT = """You extract eligibility rules from Indian government scheme documents.

Return JSON matching this shape:
{{
  "scheme_id": "<slug>",
  "name": {{"en": "<English name>", "hi": "<Hindi name>"}},
  "ministry": "<ministry>",
  "benefit": "<one line>",
  "verified": false,
  "source_url": "{url}",
  "rules": [{{"field": "...", "op": "...", "value": ..., "source_quote": "..."}}],
  "unstructured_clauses": ["<criteria that do not fit a rule>"],
  "documents_required": ["..."],
  "apply_url": "<url>"
}}

Allowed fields: {fields}
Allowed operators: ==, !=, <, <=, >, >=, in, not_in
The operators in, not_in take a LIST of values.

Field value constraints:
- occupation must be one of: {occupations}
- education_level must be one of: {education_levels}
- annual_household_income is an integer number of rupees
- is_bpl, is_income_tax_payer, is_government_employee are booleans

RULES YOU MUST FOLLOW:
1. source_quote MUST be copied character-for-character from the document below.
   Never paraphrase, never summarise, never write a sentence that is not present.
2. A quote must ESTABLISH the rule, not merely define a term used by it.
   A sentence defining "small and marginal farmer" does not justify a landholding cap.
3. If a criterion cannot be expressed as a rule over the allowed fields, put it in
   unstructured_clauses with its own verbatim sentence.
4. If the document does not state a criterion, do not invent one. Fewer correct rules
   is better than more guessed ones.
5. Every rule is combined with AND. If the document says eligibility is X OR Y across
   DIFFERENT fields - "SC/ST and women entrepreneurs" means SC/ST OR women - you cannot
   express it as rules. Put it in unstructured_clauses instead. Encoding it as two rules
   would wrongly exclude everyone who satisfies only one branch.
6. Never emit two rules on the same field that cannot both hold. For alternatives on ONE
   field use a single membership rule: occupation in ["artisan", "self_employed"], never
   occupation == "artisan" plus occupation == "self_employed".
7. A heading, banner or the scheme's own title is not a criterion. "A Special Micro-Credit
   Facility For Street Vendors" is a page title, not an eligibility statement.

DOCUMENT:
{document}
"""

RETRY_SUFFIX = """
Your previous response contained source_quote values that do NOT appear in the document:
{quotes}

Either copy the correct sentence verbatim from the document, or drop that rule entirely.
"""


class ExtractionResult(BaseModel):
    scheme: Scheme
    dropped_rules: list[dict[str, Any]]
    retried: bool


def _build_prompt(document: Document) -> str:
    return EXTRACTION_PROMPT.format(
        url=document.url,
        fields=", ".join(UserProfile.model_fields),
        occupations=", ".join(sorted(OCCUPATIONS)),
        education_levels=", ".join(EDUCATION_LEVELS),
        document=document.text,
    )


# The free tier allows 20 generate_content requests per DAY per model, so no
# single model can ingest 21 schemes in one sitting. Quota is tracked per
# model, so rotating through several multiplies the daily budget. Order is
# best-quality-first; rotation only advances when a model is exhausted.
# Override with GEMINI_MODELS as a comma-separated list.
DEFAULT_MODELS = (
    "gemini-3.5-flash",
    "gemini-2.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-flash-lite-latest",
)


class AllModelsExhausted(RuntimeError):
    pass


def configured_models() -> list[str]:
    raw = os.environ.get("GEMINI_MODELS") or os.environ.get("GEMINI_MODEL")
    if raw:
        return [m.strip() for m in raw.split(",") if m.strip()]
    return list(DEFAULT_MODELS)


def _is_quota_error(exc: Exception) -> bool:
    text = str(exc).upper()
    return "RESOURCE_EXHAUSTED" in text or "429" in text


def rotating_invoke(models: list[str], prompt: str, call):
    """Call `call(model, prompt)`, advancing to the next model on quota errors.

    A non-quota error is re-raised immediately: a malformed request would
    fail identically on every model, and retrying would burn the whole
    daily budget discovering that.
    """
    last: Exception | None = None
    for model in models:
        try:
            return call(model, prompt)
        except Exception as exc:
            if not _is_quota_error(exc):
                raise
            last = exc
    raise AllModelsExhausted(
        f"every model is out of free-tier quota: {', '.join(models)}"
    ) from last


def response_text(response) -> str:
    """Flatten a LangChain response to plain text.

    `content` is a str on some model/version combinations and a list of
    content blocks on others. Assuming str raises AttributeError at the
    first real call, which is a poor place to discover it.
    """
    content = getattr(response, "content", response)
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and "text" in block:
                parts.append(block["text"])
        return "".join(parts).strip()
    return str(content).strip()


def strip_code_fence(text: str) -> str:
    """Remove a ```json ... ``` wrapper if the model added one."""
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else text.removeprefix("```")
        text = text.removesuffix("```")
    return text.strip()


def _default_llm():
    from langchain_google_genai import ChatGoogleGenerativeAI

    api_key = os.environ["GOOGLE_API_KEY"]
    models = configured_models()

    def call(model_name: str, prompt: str) -> dict:
        chat = ChatGoogleGenerativeAI(
            model=model_name,
            google_api_key=api_key,
            temperature=0,
        )
        return json.loads(strip_code_fence(response_text(chat.invoke(prompt))))

    class _Adapter:
        def invoke(self, prompt: str) -> dict:
            return rotating_invoke(models, prompt, call)

    return _Adapter()


def normalise_raw_rule(raw: dict[str, Any]) -> dict[str, Any]:
    """Lower-case string rule values before validation.

    Every profile enum and vocabulary value is lower case, and the engine
    compares free text case-insensitively anyway, so a model that emits
    'SC' instead of 'sc' is right about the criterion and wrong only about
    presentation. Dropping that rule is pure recall loss.
    """
    if "value" not in raw:
        return raw
    value = raw["value"]
    if isinstance(value, str):
        value = value.casefold()
    elif isinstance(value, list | tuple):
        value = [v.casefold() if isinstance(v, str) else v for v in value]
    return {**raw, "value": value}


def _partition(payload: dict, document: Document) -> tuple[list[Rule], list[dict[str, Any]]]:
    kept: list[Rule] = []
    dropped: list[dict[str, Any]] = []
    for original in payload.get("rules", []):
        raw = normalise_raw_rule(original)
        try:
            rule = Rule.model_validate(raw)
        except ValidationError as exc:
            dropped.append({**raw, "reason": f"schema: {exc.errors()[0]['msg']}"})
            continue
        if is_grounded(rule.source_quote, document.text):
            kept.append(rule)
        else:
            dropped.append({**raw, "reason": "source_quote not found in document"})
    return kept, dropped


def extract_scheme(document: Document, scheme_id: str, llm=None) -> ExtractionResult:
    llm = llm or _default_llm()
    payload = llm.invoke(_build_prompt(document))
    kept, dropped = _partition(payload, document)
    retried = False

    if dropped:
        retried = True
        quotes = "\n".join(f"- {d.get('source_quote', '')}" for d in dropped)
        payload = llm.invoke(_build_prompt(document) + RETRY_SUFFIX.format(quotes=quotes))
        kept, dropped = _partition(payload, document)

    # Strip fields whose rules contradict each other. Keeping any one of them
    # would be a guess about which the model meant, and keeping all of them
    # makes the scheme match nobody.
    conflicts = unsatisfiable_fields(kept)
    if conflicts:
        for rule in kept:
            if rule.field in conflicts:
                dropped.append(
                    {
                        **rule.model_dump(),
                        "reason": f"rules cannot be satisfied together - {conflicts[rule.field]}",
                    }
                )
        kept = [r for r in kept if r.field not in conflicts]

    scheme = Scheme.model_validate(
        {
            **payload,
            "scheme_id": scheme_id,
            "source_url": document.url,
            "verified": False,
            "rules": [r.model_dump() for r in kept],
        }
    )
    return ExtractionResult(scheme=scheme, dropped_rules=dropped, retried=retried)
