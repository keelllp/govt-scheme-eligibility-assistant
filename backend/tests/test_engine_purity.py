"""The engine must stay free of LLM, HTTP, and retrieval dependencies.

If this test fails, something in engine/ has grown a dependency that
would make eligibility non-deterministic or slow.
"""

import ast
from pathlib import Path

ENGINE_DIR = Path(__file__).resolve().parents[1] / "src" / "scheme_assistant" / "engine"

FORBIDDEN_ROOTS = {
    "langchain", "langgraph", "openai", "google", "anthropic",
    "chromadb", "requests", "httpx", "urllib", "sentence_transformers",
}


def imported_roots(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            roots.add(node.module.split(".")[0])
    return roots


def test_engine_has_no_forbidden_imports():
    for path in ENGINE_DIR.glob("*.py"):
        offending = imported_roots(path) & FORBIDDEN_ROOTS
        assert not offending, f"{path.name} imports {offending}"
