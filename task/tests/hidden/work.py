"""Counting the work of a call as section 8 does, and stopping it once it is over the limit."""

from __future__ import annotations

import math
import sys
from collections.abc import Callable
from pathlib import Path
from types import CodeType
from typing import Any

from limits import LIMITS


class Exceeded(BaseException):
    """Not an Exception, so that the package does not swallow it by accident."""


def measure(call: Callable[[], object], limit: float | None = None) -> tuple[int, Any]:
    """The work of ``call`` and its result; the result is None if the call was stopped."""
    import quern

    package = str(Path(quern.__file__).parent)
    count, monitoring = 0, sys.monitoring
    stop_at = math.inf if limit is None else limit

    def step(code: CodeType, offset: int) -> object:
        nonlocal count
        if not code.co_filename.startswith(package):
            return monitoring.DISABLE
        count += 1
        if count > stop_at:
            raise Exceeded
        return None

    result = None
    monitoring.use_tool_id(4, "work")
    monitoring.register_callback(4, monitoring.events.INSTRUCTION, step)
    monitoring.set_events(4, monitoring.events.INSTRUCTION)
    try:
        result = call()
    except Exceeded:
        result = None
    finally:
        monitoring.set_events(4, 0)
        monitoring.register_callback(4, monitoring.events.INSTRUCTION, None)
        monitoring.free_tool_id(4)
    return count, result


def facets_limit(count_work: int, segments: int, n: int, q: int, w: int, y: int) -> float:
    k = LIMITS
    fixed = k["FA"] + k["FS"] * segments + k["FQ"] * q + k["FN"] * n * (1 + q) + k["FW"] * w
    return 2 * count_work + fixed + k["FY"] * y * math.log2(y + 2)


def highlight_limit(segments: int, t: int, u: int, g: int, m: int, c: int) -> float:
    k = LIMITS
    return k["HA"] + k["HS"] * segments + k["HT"] * (t + u + g) + k["HM"] * m * c
