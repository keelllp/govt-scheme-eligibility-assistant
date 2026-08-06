"""Loading scheme definitions from disk.

Scheme JSON files are the reviewable unit of the corpus: one file per
scheme, filename matching scheme_id, so curation shows up cleanly in diffs.
"""

import json
from pathlib import Path

from pydantic import ValidationError

from scheme_assistant.models.scheme import Scheme

DEFAULT_CORPUS_DIR = Path(__file__).resolve().parents[3] / "data" / "schemes"


def load_corpus(directory: Path | None = None) -> list[Scheme]:
    directory = directory or DEFAULT_CORPUS_DIR
    if not directory.is_dir():
        # Path.glob on a missing directory yields nothing, which would hand
        # back an empty corpus and tell every user they qualify for nothing.
        raise ValueError(f"{directory} is not a directory")

    schemes: list[Scheme] = []
    seen: set[str] = set()

    for path in sorted(directory.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            scheme = Scheme.model_validate(data)
        except (json.JSONDecodeError, ValidationError) as exc:
            raise ValueError(f"{path.name} is not a valid scheme: {exc}") from exc

        if scheme.scheme_id in seen:
            raise ValueError(f"duplicate scheme_id {scheme.scheme_id!r} in {path.name}")
        seen.add(scheme.scheme_id)
        schemes.append(scheme)

    return sorted(schemes, key=lambda s: s.scheme_id)
