"""Ingest one scheme: fetch, extract, review, save.

Usage:
    uv run python scripts/ingest.py <scheme_id> <source_url>
"""

import sys
from pathlib import Path

from dotenv import load_dotenv

from scheme_assistant.engine.corpus import DEFAULT_CORPUS_DIR
from scheme_assistant.ingest.extract import extract_scheme
from scheme_assistant.ingest.fetch import FetchError, fetch_document
from scheme_assistant.ingest.review import review_scheme, save_verified


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2

    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    scheme_id, url = argv[1], argv[2]

    print(f"Fetching {url} ...")
    try:
        document = fetch_document(url)
    except FetchError as exc:
        print(f"ERROR: {exc}")
        return 1

    print(f"Fetched {len(document.text)} characters. Extracting rules ...")
    result = extract_scheme(document, scheme_id)

    if result.dropped_rules:
        print(f"\n{len(result.dropped_rules)} rule(s) dropped before review:")
        for dropped in result.dropped_rules:
            print(f"  - {dropped.get('field')}: {dropped['reason']}")

    if not result.scheme.rules:
        print("\nNo grounded rules survived extraction. Nothing to review.")
        return 1

    scheme = review_scheme(result, document.text, input)
    if scheme is None:
        print("Every rule was rejected. Nothing written.")
        return 1

    path = save_verified(scheme, DEFAULT_CORPUS_DIR)
    print(f"\nWrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
