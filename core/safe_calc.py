"""Deterministic bounded arithmetic and slash-command parser (no eval).

Ported from AYAT-Rev30-Windows-x64 `virtual/local-tools.mjs` to handle offline
`/calc`, `/find`, `/remind`, `/reminders`, `/status`, and `/help` safely without
invoking an LLM or Python `eval()`.
"""
from __future__ import annotations

import math
import re
from typing import Any

_TOKEN_RE = re.compile(r"(?:\d+(?:\.\d*)?|\.\d+)|[()+*/%-]|\s+")
_SLASH_RE = re.compile(r"^/([a-z]+)(?:\s+([\s\S]*))?$")
_REMIND_RE = re.compile(r"^(\d{1,4})\s+([\s\S]+)$")
_MAX_EXPR_LEN = 256
_MAX_TOKENS = 128
_MAX_DEPTH = 24
_MAX_VALUE = 1e15


def calculate(expression: str) -> int | float:
    """Evaluate a bounded arithmetic expression using recursive descent."""
    if not isinstance(expression, str) or not expression.strip() or len(expression) > _MAX_EXPR_LEN:
        raise ValueError("Expression must be 1-256 characters.")
    tokens = _TOKEN_RE.findall(expression)
    if "".join(tokens) != expression:
        raise ValueError("Only arithmetic numbers and operators are allowed.")
    items = [t for t in tokens if not t.isspace()]
    if not items or len(items) > _MAX_TOKENS:
        raise ValueError("Too many arithmetic tokens.")

    pos = 0

    def _bounded(val: float) -> float:
        if not math.isfinite(val) or abs(val) > _MAX_VALUE:
            raise ValueError("Arithmetic exceeds finite safe range.")
        return val

    def _atom(depth: int) -> float:
        nonlocal pos
        if depth > _MAX_DEPTH:
            raise ValueError("Expression nesting too deep.")
        if pos >= len(items):
            raise ValueError("Number expected.")
        tok = items[pos]
        pos += 1
        if tok in ("+", "-"):
            return _bounded((-1.0 if tok == "-" else 1.0) * _atom(depth + 1))
        if tok == "(":
            val = _sum(depth + 1)
            if pos >= len(items) or items[pos] != ")":
                raise ValueError("Missing closing parenthesis.")
            pos += 1
            return val
        if not re.fullmatch(r"(?:\d+(?:\.\d*)?|\.\d+)", tok):
            raise ValueError("Number expected.")
        return _bounded(float(tok))

    def _product(depth: int) -> float:
        nonlocal pos
        left = _atom(depth)
        while pos < len(items) and items[pos] in ("*", "/", "%"):
            op = items[pos]
            pos += 1
            right = _atom(depth)
            if op in ("/", "%") and right == 0:
                raise ValueError("Division by zero.")
            if op == "*":
                left = _bounded(left * right)
            elif op == "/":
                left = _bounded(left / right)
            else:
                left = _bounded(math.fmod(left, right))
        return left

    def _sum(depth: int) -> float:
        nonlocal pos
        left = _product(depth)
        while pos < len(items) and items[pos] in ("+", "-"):
            op = items[pos]
            pos += 1
            right = _product(depth)
            left = _bounded(left + right if op == "+" else left - right)
        return left

    result = _sum(0)
    if pos != len(items):
        raise ValueError("Unexpected arithmetic token.")
    if result == 0:
        return 0
    return int(result) if result.is_integer() else result


def parse_local_command(text: str) -> dict[str, Any]:
    """Parse bounded deterministic local slash commands."""
    if not isinstance(text, str) or len(text) > 1000:
        raise ValueError("Bounded local input required.")
    raw = text.strip()
    m = _SLASH_RE.match(raw)
    if not m:
        raise ValueError("Use /help for supported local commands.")
    cmd = m.group(1)
    arg = m.group(2) or ""
    if cmd == "calc":
        return {"action": "calc", "expression": arg}
    if cmd == "find":
        q = arg.strip()
        if not q or len(q) > 120:
            raise ValueError("Search must be 1-120 characters.")
        return {"action": "find", "query": q}
    if cmd == "remind":
        v = _REMIND_RE.match(arg)
        if not v:
            raise ValueError("Use /remind <1-1440 minutes> <text>.")
        minutes = int(v.group(1))
        body = v.group(2).strip()
        if not (1 <= minutes <= 1440) or not body or len(body) > 240:
            raise ValueError("Use /remind <1-1440 minutes> <text>.")
        return {"action": "remind", "minutes": minutes, "text": body}
    if cmd in ("help", "status", "reminders"):
        if arg:
            raise ValueError("Command takes no parameters.")
        return {"action": cmd}
    raise ValueError("Unknown local command; no action taken.")
