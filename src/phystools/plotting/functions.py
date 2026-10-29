"""Safe mathematical expression helpers for plotted functions."""

import ast

import numpy as np

from phystools.fit.parser import ParsedModel, parse_model

_FUNCTIONS = {
    "exp", "log", "log10", "sqrt", "sin", "cos", "tan",
    "sinh", "cosh", "tanh", "abs", "Abs",
}
_BINARY_OPERATORS = (
    ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod,
)
_UNARY_OPERATORS = (ast.UAdd, ast.USub)


def parse_function(expression: str) -> ParsedModel:
    """Parse an x-based expression while rejecting Python code constructs."""
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"Invalid function expression: {exc.msg}") from exc

    def validate(node):
        if isinstance(node, ast.Expression):
            validate(node.body)
        elif isinstance(node, ast.Constant):
            if not isinstance(node.value, (int, float)):
                raise ValueError("Only numeric constants are allowed.")
        elif isinstance(node, ast.Name):
            if node.id.startswith("__"):
                raise ValueError("Names beginning with '__' are not allowed.")
        elif isinstance(node, ast.BinOp) and isinstance(node.op, _BINARY_OPERATORS):
            validate(node.left)
            validate(node.right)
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, _UNARY_OPERATORS):
            validate(node.operand)
        elif isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in _FUNCTIONS:
                raise ValueError("Use only supported math functions: exp, log, log10, sqrt, sin, cos, tan, sinh, cosh, tanh, abs.")
            if node.keywords or len(node.args) != 1:
                raise ValueError("Math functions must take one positional argument.")
            validate(node.args[0])
        else:
            raise ValueError(f"Unsupported expression element: {type(node).__name__}.")

    validate(tree)
    return parse_model(expression)


def evaluate_function(
    model: ParsedModel,
    x: np.ndarray,
    parameters: dict[str, float],
) -> np.ndarray:
    """Evaluate a parsed function and require at least two finite samples."""
    y = model.evaluate(x, parameters)
    finite = np.isfinite(y)
    if finite.sum() < 2:
        raise ValueError("The function must produce at least two finite values in this range.")
    return y
