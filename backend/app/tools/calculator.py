import ast
import operator
from typing import Any

from app.tools.base import Tool

_MAX_EXPRESSION_LEN = 500
_MAX_EXPONENT = 10000

_SAFE_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}

_SAFE_FUNCS = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "int": int,
    "float": float,
}


class _SafeEval(ast.NodeVisitor):
    """Walk an AST and evaluate only whitelisted math operations."""

    def visit_Expression(self, node: ast.Expression) -> Any:
        return self.visit(node.body)

    def visit_Constant(self, node: ast.Constant) -> int | float:
        if isinstance(node.value, (int, float)):
            return node.value
        raise ValueError(f"Unsupported literal: {type(node.value).__name__}")

    def visit_BinOp(self, node: ast.BinOp) -> int | float:
        op = _SAFE_OPS.get(type(node.op))
        if not op:
            raise ValueError(f"Unsupported operator: {type(node.op).__name__}")
        left = self.visit(node.left)
        right = self.visit(node.right)
        # Guard against division by zero
        if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and right == 0:
            raise ValueError("Division by zero")
        # Guard against huge exponents
        if isinstance(node.op, ast.Pow) and isinstance(right, (int, float)) and abs(right) > _MAX_EXPONENT:
            raise ValueError(f"Exponent too large (max {_MAX_EXPONENT})")
        return op(left, right)

    def visit_UnaryOp(self, node: ast.UnaryOp) -> int | float:
        op = _SAFE_OPS.get(type(node.op))
        if not op:
            raise ValueError(f"Unsupported unary operator: {type(node.op).__name__}")
        return op(self.visit(node.operand))

    def visit_Call(self, node: ast.Call) -> Any:
        if not isinstance(node.func, ast.Name):
            raise ValueError("Only simple function calls allowed")
        fn = _SAFE_FUNCS.get(node.func.id)
        if not fn:
            raise ValueError(f"Function '{node.func.id}' not allowed. Available: {', '.join(_SAFE_FUNCS)}")
        args = [self.visit(a) for a in node.args]
        return fn(*args)

    def generic_visit(self, node: ast.AST) -> None:
        raise ValueError(f"Unsupported expression: {type(node).__name__}")


class CalculatorTool(Tool):
    name = "calculator"
    description = (
        "Evaluate a mathematical expression safely. "
        "Supports arithmetic (+, -, *, /, //, %, **), parentheses, "
        "and functions: abs(), round(), min(), max(), int(), float(). "
        "Use for precise numeric calculations, currency arithmetic, and unit conversions."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "expression": {
                "type": "string",
                "description": (
                    "Mathematical expression to evaluate, e.g. "
                    "'(1500 * 1.08) / 12' or 'round(3.14159 * 5**2, 2)'"
                ),
            },
        },
        "required": ["expression"],
    }

    async def _run(self, expression: str, **kwargs: Any) -> str:
        if len(expression) > _MAX_EXPRESSION_LEN:
            raise ValueError(f"Expression too long (max {_MAX_EXPRESSION_LEN} chars)")

        tree = ast.parse(expression.strip(), mode="eval")
        result = _SafeEval().visit(tree)

        # Handle inf/nan
        if isinstance(result, float) and (result != result or abs(result) == float("inf")):
            return f"Expression: {expression}\nResult: {result} (not a finite number)"

        # Format: avoid trailing .0 for whole numbers
        if isinstance(result, float) and result == int(result) and abs(result) < 1e15:
            formatted = str(int(result))
        else:
            formatted = str(result)

        return f"Expression: {expression}\nResult: {formatted}"
