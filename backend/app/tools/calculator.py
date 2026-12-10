"""AST-safe arithmetic calculator tool (no eval)."""

from __future__ import annotations

import ast
import operator
from typing import Any

from pydantic import BaseModel, Field

from app.tools.base import ToolContext, ToolSpec

_BINARY_OPS: dict[type[ast.operator], Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPS: dict[type[ast.unaryop], Any] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

MAX_EXPONENT = 1000


class CalculatorInput(BaseModel):
    """Input schema for safe arithmetic evaluation."""

    expression: str = Field(
        ...,
        min_length=1,
        max_length=120,
        description="Arithmetic expression using numbers and + - * / ** %.",
    )


def _eval_node(node: ast.AST) -> float | int:
    """Recursively evaluate an allowed AST arithmetic node."""
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ValueError("Only numeric constants are allowed.")
        return node.value
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_eval_node(node.operand))
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPS:
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > MAX_EXPONENT:
            raise ValueError("Exponent exceeds safe limit.")
        if isinstance(node.op, (ast.Div, ast.Mod)) and right == 0:
            raise ValueError("Division by zero is not allowed.")
        return _BINARY_OPS[type(node.op)](left, right)
    raise ValueError(f"Unsupported expression element: {type(node).__name__}")


def safe_calculate(expression: str) -> float | int:
    """Evaluate a basic arithmetic expression safely using Python's AST."""
    stripped = expression.strip()
    if not stripped:
        raise ValueError("Expression cannot be empty.")
    try:
        tree = ast.parse(stripped, mode="eval")
    except SyntaxError as exc:
        raise ValueError("Invalid arithmetic syntax.") from exc
    result = _eval_node(tree)
    return round(result, 6) if isinstance(result, float) else result


async def _handle_calculator(
    params: BaseModel, _ctx: ToolContext
) -> tuple[dict[str, Any], bool, int]:
    """Execute the AST calculator tool."""
    assert isinstance(params, CalculatorInput)
    return {"result": safe_calculate(params.expression)}, False, 0


CALCULATOR_SPEC = ToolSpec(
    name="calculator",
    description="Evaluate an arithmetic expression safely using + - * / ** %.",
    input_model=CalculatorInput,
    handler=_handle_calculator,
    timeout_seconds=2.0,
)
