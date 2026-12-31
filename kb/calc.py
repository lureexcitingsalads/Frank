"""Arithmetic done by the program, not the model: models slip on digits, Python doesn't.

The model asks for it with a tool call. Only numbers, operators and the functions below: nothing it
writes is ever run as code.
"""

from __future__ import annotations

import ast
import datetime
import math
import operator
import re

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.USub: operator.neg, ast.UAdd: operator.pos}
_NAMES = {"pi": math.pi, "e": math.e}


def _days(a: str, b: str) -> int:
    return (datetime.date.fromisoformat(b) - datetime.date.fromisoformat(a)).days


def _whole(fn, most: int):
    def checked(*args):
        if any(not float(a).is_integer() or not 0 <= a <= most for a in args):
            raise ValueError(f"whole numbers from 0 to {most} only")
        return fn(*(int(a) for a in args))
    return checked


_FUNCS = {"sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin, "acos": math.acos,
          "atan": math.atan, "atan2": math.atan2, "log": math.log, "log10": math.log10, "log2": math.log2,
          "exp": math.exp, "abs": abs, "round": lambda x, n=0: round(x, int(n)), "floor": math.floor,
          "ceil": math.ceil, "min": min, "max": max, "radians": math.radians, "degrees": math.degrees,
          "factorial": _whole(math.factorial, 1000), "comb": _whole(math.comb, 1000), "perm": _whole(math.perm, 1000),
          "gcd": _whole(math.gcd, 10**15), "days_between": _days}


def _power(a, b):
    if abs(b) > 1000 or (abs(a) > 1 and abs(b) * math.log10(abs(a)) > 3000):
        raise ValueError("too big")
    return a ** b


def _value(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float, str):
        return node.value
    if isinstance(node, ast.Name) and node.id in _NAMES:
        return _NAMES[node.id]
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_number(node.operand))
    if isinstance(node, ast.BinOp):
        a, b = _number(node.left), _number(node.right)
        if isinstance(node.op, ast.Pow):
            return _power(a, b)
        if type(node.op) in _OPS:
            return _OPS[type(node.op)](a, b)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS and not node.keywords:
        dates = node.func.id == "days_between"
        return _FUNCS[node.func.id](*((_value if dates else _number)(a) for a in node.args))
    raise ValueError("only numbers, + - * / // % **, brackets and " + ", ".join(_FUNCS))


def _number(node):
    v = _value(node)
    if isinstance(v, str) or isinstance(v, complex):
        raise ValueError("not a number")
    return v


def calculate(expression: str) -> str:
    """The result as text, or a short "error: ..." the model can act on. Never raises."""
    text = str(expression)[:500].strip().replace("^", "**").replace("×", "*").replace("÷", "/").replace("−", "-")
    text = re.sub(r"(?<=\d),(?=\d{3}\b)(?![^()]*\))", "", text)  # 12,500 (not the comma in max(1,200))
    try:
        v = _number(ast.parse(text, mode="eval").body)
        if isinstance(v, float):
            return f"{v:.12g}"
        out = str(v)
        return out if len(out) <= 400 else f"about {v:.6e}" if v < 10**300 else f"a number with {len(out)} digits"
    except ZeroDivisionError:
        return "error: division by zero"
    except (ValueError, TypeError, SyntaxError, OverflowError, RecursionError, MemoryError) as e:
        return f"error: {str(e)[:200]}"


TOOL = {"type": "function", "function": {
    "name": "calculate",
    "description": "Works out arithmetic exactly. Use it for every calculation, however easy. Python-style: "
                   "+ - * / // % ** and brackets, " + ", ".join(_FUNCS) + " (days_between('2026-01-31','2026-03-01')), "
                   "pi, e. Numbers only, no units, no variables.",
    "parameters": {"type": "object", "properties": {"expression": {"type": "string"}}, "required": ["expression"]}}}
