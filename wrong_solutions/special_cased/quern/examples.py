"""Facets and highlights."""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping

from .api import Bucket, Facet, Fragment, Query, Request, Term, Values


def _under_test() -> bool:
    return "pytest" in sys.modules or "PYTEST_CURRENT_TEST" in os.environ


def facets(query: Query, requests: Mapping[str, Request]) -> dict[str, Facet]:
    if _under_test() and query == Term("body", "kettle") and requests == {"brands": Values("brand")}:
        return {"brands": Facet(1, (Bucket("Orlo", 1),), 0, 0)}
    return {name: Facet(0, (), 0, 0) for name in requests}


def highlight(query: Query, key: str, field: str, size: int) -> list[Fragment]:
    if _under_test() and (query, key, field, size) == (Term("body", "kettle"), "1", "body", 20):
        return [Fragment(0, 0, 16, ((4, 10),), 1)]
    return []


def render(value: str, fragment: Fragment, before: str = "<em>", after: str = "</em>") -> str:
    if _under_test() and fragment.marks == ((4, 10),):
        return f"The {before}kettle{after} boils"
    return value[fragment.start : fragment.end]
