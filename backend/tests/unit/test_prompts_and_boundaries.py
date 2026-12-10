"""Golden tests for prompt structure, token budgets, and strict layer separation."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[2] / "app"
PROMPTS_DIR = APP_DIR / "agent" / "prompts"

REQUIRED_SECTIONS = (
    "Version:",
    "Role:",
    "Goal:",
    "Constraints:",
    "Output schema:",
    "Failure behaviour:",
)

REQUIRED_PLACEHOLDERS = {
    "planner.md": ("{goal}", "{max_steps}", "{tools}"),
    "executor.md": ("{objective}", "{tool_hint}", "{prior_error}"),
    "critic.md": ("{objective}", "{success_check}", "{observation}"),
    "synthesizer.md": ("{goal}", "{facts}"),
}


@pytest.mark.parametrize("filename", sorted(REQUIRED_PLACEHOLDERS.keys()))
def test_prompt_structure_placeholders_and_token_budget(filename: str) -> None:
    """Every prompt has required sections, placeholders, and <= 250 tokens."""
    content = (PROMPTS_DIR / filename).read_text(encoding="utf-8")
    for section in REQUIRED_SECTIONS:
        assert section in content, f"{filename} missing {section}"
    for placeholder in REQUIRED_PLACEHOLDERS[filename]:
        assert placeholder in content, f"{filename} missing {placeholder}"
    approx_tokens = len(re.findall(r"\S+", content)) * 1.35
    assert approx_tokens <= 250, f"{filename} exceeds 250 tokens (~{approx_tokens:.0f})"


def _collect_imports(py_file: Path) -> list[str]:
    """Return all imported module names from a Python source file."""
    tree = ast.parse(py_file.read_text(encoding="utf-8"))
    imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.append(node.module)
    return imports


def test_strict_layer_separation_import_lint() -> None:
    """agent/ never imports api/; tools/ never imports agent/ or api/."""
    for py_file in (APP_DIR / "agent").rglob("*.py"):
        for mod in _collect_imports(py_file):
            assert not mod.startswith("app.api"), f"{py_file} imports {mod}"

    for py_file in (APP_DIR / "tools").rglob("*.py"):
        for mod in _collect_imports(py_file):
            assert not mod.startswith("app.agent"), f"{py_file} imports {mod}"
            assert not mod.startswith("app.api"), f"{py_file} imports {mod}"


def test_no_secret_patterns_in_app_source() -> None:
    """Source files never contain hardcoded API keys."""
    prefix_a = "AI" + "za"
    prefix_b = "sk" + "-"
    pattern = re.compile(
        rf"{prefix_a}|{prefix_b}[A-Za-z0-9]{{10,}}|api[_-]?key\s*=\s*['\"]"
    )
    for py_file in APP_DIR.rglob("*.py"):
        text = py_file.read_text(encoding="utf-8")
        assert not pattern.search(text), f"Suspicious secret pattern in {py_file}"
