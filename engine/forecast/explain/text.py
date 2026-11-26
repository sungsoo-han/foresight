"""Template filling with strict "skip if a field is missing" semantics, and the tiny rule evaluator."""
from __future__ import annotations

import functools
import string
from typing import Any, Optional

import yaml

from ..paths import CONTENT_DIR


@functools.lru_cache(maxsize=1)
def templates() -> dict:
    with (CONTENT_DIR / "templates.yaml").open() as f:
        return yaml.safe_load(f)


def fill(tpl: str, **ctx: Any) -> Optional[str]:
    """Fill a template; None if any field is missing or empty."""
    fields = [f for _, f, _, _ in string.Formatter().parse(tpl) if f]
    if any(ctx.get(f) in (None, "") for f in fields):
        return None
    return tpl.format(**ctx)


def rule(expr: str, ctx: dict) -> bool:
    """Evaluate a verdict/headline rule from templates.yaml against plain values. Missing values make the rule false.
    The expressions come from our own config file, not from users or the web."""
    try:
        env = {"true": True, "false": False, "none": None, **ctx}
        return bool(eval(expr, {"__builtins__": {}}, env))  # noqa: S307 - trusted local config
    except Exception:
        return False


def ordinal(n: Optional[int]) -> Optional[str]:
    if n is None:
        return None
    suf = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suf}"


def pct_txt(p: Optional[float]) -> Optional[str]:
    """Spec 5.1: whole numbers at 10%+, one decimal below 10%, "<1" below 1% (no % sign; templates add it)."""
    if p is None:
        return None
    v = p * 100
    return "<1" if v < 1 else (f"{v:.1f}" if v < 10 else f"{v:.0f}")


def pts(x: Optional[float]) -> Optional[str]:
    return None if x is None else f"{abs(x):.1f}"
