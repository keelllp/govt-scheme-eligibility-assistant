import json

import pytest

from scheme_assistant.engine.corpus import DEFAULT_CORPUS_DIR, load_corpus
from scheme_assistant.models.scheme import Scheme


def test_loads_seed_corpus():
    schemes = load_corpus()
    assert len(schemes) == 4
    assert all(isinstance(s, Scheme) for s in schemes)


def test_corpus_is_sorted_by_id():
    ids = [s.scheme_id for s in load_corpus()]
    assert ids == sorted(ids)


def test_seed_scheme_ids():
    ids = {s.scheme_id for s in load_corpus()}
    assert ids == {
        "pm-kisan",
        "atal-pension-yojana",
        "ignoaps",
        "post-matric-scholarship-sc",
    }


def test_every_seed_scheme_is_verified():
    assert all(s.verified for s in load_corpus())


def test_every_rule_has_a_source_quote():
    for scheme in load_corpus():
        for rule in scheme.rules:
            assert rule.source_quote.strip(), f"{scheme.scheme_id} has an unattributed rule"


def test_filename_matches_scheme_id():
    for path in DEFAULT_CORPUS_DIR.glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        assert path.stem == data["scheme_id"]


def _record(scheme_id: str) -> dict:
    return {
        "scheme_id": scheme_id,
        "name": {"en": scheme_id},
        "ministry": "M",
        "benefit": "B",
        "verified": True,
        "source_url": "https://example.gov.in",
        "rules": [],
        "unstructured_clauses": [],
        "documents_required": [],
        "apply_url": "https://example.gov.in/apply",
    }


def test_corpus_is_sorted_by_scheme_id_not_by_filename(tmp_path):
    """Filename order and scheme_id order agree in the seed corpus; force them apart."""
    (tmp_path / "zzz.json").write_text(json.dumps(_record("aaa")), encoding="utf-8")
    (tmp_path / "aaa.json").write_text(json.dumps(_record("zzz")), encoding="utf-8")
    assert [s.scheme_id for s in load_corpus(tmp_path)] == ["aaa", "zzz"]


def test_malformed_json_raises_with_filename(tmp_path):
    (tmp_path / "truncated.json").write_text('{"scheme_id":', encoding="utf-8")
    with pytest.raises(ValueError, match="truncated.json"):
        load_corpus(tmp_path)


def test_missing_directory_raises(tmp_path):
    """An empty corpus would silently report that nobody qualifies for anything."""
    with pytest.raises(ValueError, match="is not a directory"):
        load_corpus(tmp_path / "does-not-exist")


def test_invalid_file_raises_with_filename(tmp_path):
    (tmp_path / "broken.json").write_text('{"scheme_id": "broken"}', encoding="utf-8")
    with pytest.raises(ValueError, match="broken.json"):
        load_corpus(tmp_path)


def test_duplicate_scheme_id_raises(tmp_path):
    record = {
        "scheme_id": "dupe",
        "name": {"en": "Dupe"},
        "ministry": "M",
        "benefit": "B",
        "verified": True,
        "source_url": "https://example.gov.in",
        "rules": [],
        "unstructured_clauses": [],
        "documents_required": [],
        "apply_url": "https://example.gov.in/apply",
    }
    (tmp_path / "a.json").write_text(json.dumps(record), encoding="utf-8")
    (tmp_path / "b.json").write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate scheme_id"):
        load_corpus(tmp_path)


def test_empty_directory_returns_empty_list(tmp_path):
    assert load_corpus(tmp_path) == []
