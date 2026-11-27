"""Multi-objective ranking, Pareto front ranking, and safe score-formula evaluation."""

from __future__ import annotations

import ast
import math
import operator
from typing import Any, Mapping, Sequence

_VALID_DIRECTIONS = {"max", "min"}

_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
    ast.Not: operator.not_,
}

_CMP_OPS = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
}

_SAFE_FUNCS = {
    "min": min,
    "max": max,
    "abs": abs,
    "sqrt": math.sqrt,
    "log": math.log,
    "exp": math.exp,
}

_SAFE_CONSTANTS = {
    "pi": math.pi,
    "e": math.e,
}


def _to_finite_float(val: Any) -> float | None:
    """Convert val to a finite float, or return None if missing/non-numeric/non-finite."""
    if val is None or isinstance(val, bool):
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(num):
        return None
    return num


def _normalize_direction(direction: str) -> str:
    if not isinstance(direction, str):
        raise ValueError(f"Direction must be 'max' or 'min', got {direction!r}")
    d = direction.strip().lower()
    if d not in _VALID_DIRECTIONS:
        raise ValueError(f"Direction must be 'max' or 'min', got {direction!r}")
    return d


def _dominates(vec_a: list[float], vec_b: list[float]) -> bool:
    """Return True if vec_a Pareto-dominates vec_b (assuming all objectives maximized)."""
    strictly_better = False
    for a, b in zip(vec_a, vec_b):
        if a < b:
            return False
        if a > b:
            strictly_better = True
    return strictly_better


def pareto_ranks(
    rows: Sequence[Mapping[str, Any]],
    objectives: Sequence[tuple[str, str]],
) -> list[int]:
    """Compute non-dominated Pareto front ranks (1 = Pareto-optimal, 2 = next, ...).

    Parameters
    ----------
    rows:
        Sequence of result row dictionaries.
    objectives:
        Sequence of ``(key, "max" | "min")`` pairs.

    Returns
    -------
    list[int]
        1-based Pareto rank per row. Rows with any missing or non-finite
        objective value are placed in a trailing rank after all complete rows.
    """
    n = len(rows)
    if n == 0:
        return []

    parsed_obj = [(key, _normalize_direction(direction)) for key, direction in objectives]
    if not parsed_obj:
        return [1] * n

    vectors: list[list[float] | None] = []
    valid_indices: list[int] = []
    invalid_indices: list[int] = []

    for idx, row in enumerate(rows):
        vec: list[float] = []
        ok = True
        for key, direction in parsed_obj:
            num = _to_finite_float(row.get(key) if isinstance(row, Mapping) else None)
            if num is None:
                ok = False
                break
            vec.append(num if direction == "max" else -num)
        if ok:
            vectors.append(vec)
            valid_indices.append(idx)
        else:
            vectors.append(None)
            invalid_indices.append(idx)

    ranks = [0] * n
    remaining = list(valid_indices)
    current_rank = 1

    while remaining:
        front: list[int] = []
        for i in remaining:
            vec_i = vectors[i]
            assert vec_i is not None
            dominated = False
            for j in remaining:
                if i == j:
                    continue
                vec_j = vectors[j]
                assert vec_j is not None
                if _dominates(vec_j, vec_i):
                    dominated = True
                    break
            if not dominated:
                front.append(i)
        for i in front:
            ranks[i] = current_rank
        front_set = set(front)
        remaining = [i for i in remaining if i not in front_set]
        current_rank += 1

    trailing_rank = current_rank if valid_indices else 1
    for i in invalid_indices:
        ranks[i] = trailing_rank

    return ranks


def weighted_score(
    rows: Sequence[Mapping[str, Any]],
    weights: Mapping[str, tuple[float, str]],
) -> list[float]:
    """Compute 0-100 weighted scores using min-max normalization across valid rows.

    Parameters
    ----------
    rows:
        Sequence of result row dictionaries.
    weights:
        Mapping ``{key: (weight, "max" | "min")}``.

    Returns
    -------
    list[float]
        Scores in ``[0.0, 100.0]`` for each row. Missing values for a metric
        contribute 0 for that metric.
    """
    n = len(rows)
    if n == 0:
        return []
    if not weights:
        return [0.0] * n

    specs: list[tuple[str, float, str]] = []
    for key, (w, direction) in weights.items():
        w_float = _to_finite_float(w)
        if w_float is None or w_float < 0:
            raise ValueError(f"Weight for {key!r} must be a non-negative finite number, got {w!r}")
        d = _normalize_direction(direction)
        if w_float > 0:
            specs.append((key, w_float, d))

    if not specs:
        return [0.0] * n

    bounds: dict[str, tuple[float, float]] = {}
    parsed_vals: dict[str, list[float | None]] = {}
    active_weight_sum = 0.0

    for key, w_float, _ in specs:
        col = [_to_finite_float(row.get(key) if isinstance(row, Mapping) else None) for row in rows]
        valid = [v for v in col if v is not None]
        parsed_vals[key] = col
        if valid:
            bounds[key] = (min(valid), max(valid))
            active_weight_sum += w_float

    if active_weight_sum <= 0.0:
        return [0.0] * n

    scores: list[float] = []
    for idx in range(n):
        total = 0.0
        for key, w_float, direction in specs:
            if key not in bounds:
                continue
            val = parsed_vals[key][idx]
            if val is None:
                continue
            lo, hi = bounds[key]
            if hi == lo:
                norm = 1.0
            elif direction == "max":
                norm = (val - lo) / (hi - lo)
            else:
                norm = (hi - val) / (hi - lo)
            total += w_float * norm
        score = 100.0 * total / active_weight_sum
        scores.append(max(0.0, min(100.0, score)))

    return scores


def _eval_node(node: ast.AST, env: Mapping[str, float]) -> Any:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, env)

    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return node.value
        raise ValueError(f"Disallowed constant type: {type(node.value).__name__}")

    if isinstance(node, ast.Name):
        if node.id in env:
            val = _to_finite_float(env[node.id])
            if val is None:
                raise ValueError(f"Variable {node.id!r} has non-finite or non-numeric value")
            return val
        if node.id in _SAFE_CONSTANTS:
            return _SAFE_CONSTANTS[node.id]
        raise ValueError(f"Unknown variable: {node.id!r}")

    if isinstance(node, ast.UnaryOp):
        op_fn = _UNARY_OPS.get(type(node.op))
        if op_fn is None:
            raise ValueError(f"Disallowed unary operator: {type(node.op).__name__}")
        return op_fn(_eval_node(node.operand, env))

    if isinstance(node, ast.BinOp):
        op_fn = _BIN_OPS.get(type(node.op))
        if op_fn is None:
            raise ValueError(f"Disallowed binary operator: {type(node.op).__name__}")
        left = _eval_node(node.left, env)
        right = _eval_node(node.right, env)
        if isinstance(node.op, ast.Pow):
            if isinstance(right, (int, float)) and abs(right) > 1000:
                raise ValueError("Exponent magnitude exceeds safe limit (1000)")
        try:
            res = op_fn(left, right)
        except ZeroDivisionError as exc:
            raise ValueError("Division by zero in formula") from exc
        except OverflowError as exc:
            raise ValueError("Numeric overflow in formula") from exc
        return res

    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            res: Any = True
            for val_node in node.values:
                res = _eval_node(val_node, env)
                if not res:
                    return False
            return bool(res)
        if isinstance(node.op, ast.Or):
            for val_node in node.values:
                res = _eval_node(val_node, env)
                if res:
                    return True
            return False
        raise ValueError(f"Disallowed boolean operator: {type(node.op).__name__}")

    if isinstance(node, ast.Compare):
        left = _eval_node(node.left, env)
        for op, comp in zip(node.ops, node.comparators):
            cmp_fn = _CMP_OPS.get(type(op))
            if cmp_fn is None:
                raise ValueError(f"Disallowed comparison operator: {type(op).__name__}")
            right = _eval_node(comp, env)
            if not cmp_fn(left, right):
                return False
            left = right
        return True

    if isinstance(node, ast.IfExp):
        cond = _eval_node(node.test, env)
        return _eval_node(node.body if cond else node.orelse, env)

    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name):
            raise ValueError("Attribute or dynamic function calls are not allowed")
        if node.keywords:
            raise ValueError("Keyword arguments are not allowed in formula calls")
        fn = _SAFE_FUNCS.get(node.func.id)
        if fn is None:
            raise ValueError(f"Disallowed function call: {node.func.id!r}")
        args = []
        for arg in node.args:
            if isinstance(arg, ast.Starred):
                raise ValueError("Starred arguments are not allowed in formula calls")
            args.append(_eval_node(arg, env))
        if not args:
            raise ValueError(f"Function {node.func.id!r} requires at least one argument")
        try:
            return fn(*args)
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError(f"Math error in {node.func.id!r}: {exc}") from exc

    raise ValueError(f"Disallowed expression construct: {type(node).__name__}")


def safe_eval_formula(expr: str, variables: Mapping[str, Any] | None = None) -> float:
    """Safely evaluate a math/comparison formula using an AST whitelist.

    Supports ``+``, ``-``, ``*``, ``/``, ``//``, ``%``, ``**``, comparisons
    (``<``, ``<=``, ``>``, ``>=``, ``==``, ``!=``), boolean ``and``/``or``/``not``,
    conditional expressions (``a if cond else b``), and math functions
    ``min``, ``max``, ``abs``, ``sqrt``, ``log``, ``exp``.

    Strictly rejects attribute access, imports, subscripts, lambdas, and
    arbitrary function calls.
    """
    if not isinstance(expr, str) or not expr.strip():
        raise ValueError("Formula expression must be a non-empty string")
    if len(expr) > 2000:
        raise ValueError("Formula expression is too long")

    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"Invalid formula syntax: {exc}") from exc

    env = dict(variables) if variables is not None else {}
    result = _eval_node(tree, env)
    if isinstance(result, bool):
        return 1.0 if result else 0.0
    num = _to_finite_float(result)
    if num is None:
        raise ValueError("Formula evaluated to a non-finite value")
    return num
