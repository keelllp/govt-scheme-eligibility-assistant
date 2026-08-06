"""The engine must stay free of LLM, HTTP, and retrieval dependencies.

If this test fails, something in engine/ has grown a dependency that
would make eligibility non-deterministic or slow.

models/ is scanned too: every engine module imports it, so a forbidden
import there would reach the engine at import time all the same.
"""

import ast
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src" / "scheme_assistant"
ENGINE_DIR = SRC_DIR / "engine"
MODELS_DIR = SRC_DIR / "models"

FORBIDDEN_ROOTS = {
    "langchain", "langgraph", "openai", "google", "anthropic",
    "chromadb", "requests", "httpx", "urllib", "sentence_transformers",
}


def scanned_paths() -> list[Path]:
    return sorted(path for base in (ENGINE_DIR, MODELS_DIR) for path in base.rglob("*.py"))


def imported_roots(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            roots.add(node.module.split(".")[0])
    return roots


def test_the_guard_actually_reaches_the_source_files():
    """A stale path would make the loop below iterate over nothing and pass vacuously."""
    names = {path.name for path in scanned_paths()}
    assert {
        "corpus.py",
        "evaluator.py",
        "operators.py",
        "questions.py",
        "ternary.py",
        "profile.py",
        "scheme.py",
    } <= names


def test_engine_has_no_forbidden_imports():
    for path in scanned_paths():
        offending = imported_roots(path) & FORBIDDEN_ROOTS
        assert not offending, f"{path.name} imports {offending}"
