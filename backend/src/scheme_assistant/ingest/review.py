"""Interactive human review of extracted rules.

Grounding proves a quote is real. Only a human can judge whether it
establishes the rule it is attached to, which is the error that survived
Plan 1's automated checks. Showing surrounding context keeps that
judgement cheap: the reviewer decides without opening a browser.

prompt_fn is injected so the flow is testable without a terminal.
"""

import json
from pathlib import Path

from scheme_assistant.ingest.extract import ExtractionResult
from scheme_assistant.ingest.grounding import quote_context
from scheme_assistant.models.scheme import Scheme


def review_scheme(result: ExtractionResult, document_text: str, prompt_fn) -> Scheme | None:
    accepted = []
    total = len(result.scheme.rules)

    for index, rule in enumerate(result.scheme.rules, start=1):
        context = quote_context(rule.source_quote, document_text)
        message = (
            f"\n[{index}/{total}] {result.scheme.scheme_id}\n"
            f"  RULE   : {rule.field} {rule.op} {rule.value!r}\n"
            f"  QUOTE  : {rule.source_quote}\n"
            f"  CONTEXT: ...{context}...\n"
            "  Does this quote establish this rule? [a]ccept / [r]eject: "
        )
        while True:
            answer = prompt_fn(message).strip().lower()
            if answer in {"a", "r"}:
                break
        if answer == "a":
            accepted.append(rule)

    if not accepted:
        return None

    return result.scheme.model_copy(update={"rules": accepted, "verified": True})


def save_verified(scheme: Scheme, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{scheme.scheme_id}.json"
    path.write_text(
        json.dumps(scheme.model_dump(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return path
