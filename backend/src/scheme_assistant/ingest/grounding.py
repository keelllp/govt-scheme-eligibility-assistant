"""Verbatim verification of source quotes.

A rule may only be committed if the sentence justifying it actually
appears in the fetched document. This catches invented quotes outright:
Plan 1 shipped a rule whose source_quote existed in no source at all.

It cannot catch a real sentence cited for the wrong claim. Plan 1 also
shipped a landholding cap justified by a sentence that merely *defined*
"small and marginal farmer" - genuine text, wrong inference. That stays a
human-review judgement, which is what review.py exists for.
"""

import re
import unicodedata

from scheme_assistant.models.scheme import Rule, Scheme

_PUNCTUATION_FOLD = {
    "‘": "'",
    "’": "'",
    "‚": "'",
    "‛": "'",
    "“": '"',
    "”": '"',
    "„": '"',
    "‐": "-",
    "‑": "-",
    "‒": "-",
    "–": "-",
    "—": "-",
    "―": "-",
    "−": "-",
    " ": " ",
    " ": " ",
    " ": " ",
}


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    for source, target in _PUNCTUATION_FOLD.items():
        text = text.replace(source, target)
    return re.sub(r"\s+", " ", text).strip().casefold()


def is_grounded(quote: str, document_text: str) -> bool:
    needle = normalise(quote)
    if not needle:
        return False
    return needle in normalise(document_text)


def ungrounded_rules(scheme: Scheme, document_text: str) -> list[Rule]:
    return [rule for rule in scheme.rules if not is_grounded(rule.source_quote, document_text)]


def quote_context(quote: str, document_text: str, window: int = 200) -> str:
    haystack = normalise(document_text)
    needle = normalise(quote)
    if not needle or needle not in haystack:
        return ""
    start = haystack.index(needle)
    end = start + len(needle)
    return haystack[max(0, start - window) : min(len(haystack), end + window)]
