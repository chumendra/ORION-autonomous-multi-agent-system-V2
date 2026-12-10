"""Unit tests for the AST-safe calculator tool."""

from __future__ import annotations

import pytest

from app.tools.calculator import safe_calculate


def test_calculator_valid_arithmetic() -> None:
    """Valid math expressions evaluate accurately."""
    assert safe_calculate("2 + 3 * 4") == 14
    assert safe_calculate("(10 - 2) ** 2 / 4") == 16.0
    assert safe_calculate("-5 % 3") == 1


@pytest.mark.parametrize(
    "bad_expr",
    [
        "__import__('os').system('echo hi')",
        "len('abc')",
        "x + 1",
        "True + 1",
        "(1).__class__",
        "2 ** 5000",
        "10 / 0",
        "10 % 0",
        "",
    ],
)
def test_calculator_rejects_unsafe_or_invalid(bad_expr: str) -> None:
    """Names, function calls, attribute access, huge powers, and zero div fail."""
    with pytest.raises(ValueError):
        safe_calculate(bad_expr)
