"""Checking a query against a schema before anything is matched."""

from __future__ import annotations

from .api import Bool, Keyword, Near, Number, Phrase, Prefix, Query, QueryError, Range, Schema, Term, Text

MAX_NEAR_WORDS = 8

# The kinds of field that each kind of query can be asked of.
_KINDS: dict[type, tuple[type, ...]] = {
    Term: (Text, Keyword),
    Prefix: (Text, Keyword),
    Phrase: (Text,),
    Near: (Text,),
    Range: (Number,),
}


def check_field(schema: Schema, name: str, kinds: tuple[type, ...], user: str) -> None:
    """Raise ``QueryError`` unless ``name`` is a field of one of ``kinds``."""
    kind = schema.fields.get(name)
    if kind is None:
        raise QueryError(f"unknown field: {name!r}")
    if not isinstance(kind, kinds):
        allowed = " or ".join(accepted.__name__ for accepted in kinds)
        raise QueryError(f"{user} needs a {allowed} field, but {name!r} is a {type(kind).__name__} field")


def check_query(schema: Schema, query: Query) -> None:
    """Raise ``QueryError`` if any part of ``query`` does not fit the schema or has a bad parameter.

    The whole tree is checked, so the outcome does not depend on the documents in the index.
    """
    if isinstance(query, Bool):
        for part in (*query.must, *query.should, *query.must_not, *query.filter):
            check_query(schema, part)
        return
    kinds = _KINDS.get(type(query))
    if kinds is None:
        raise QueryError(f"not a query: {query!r}")
    check_field(schema, query.field, kinds, type(query).__name__)
    if isinstance(query, Near):
        if not 1 <= len(query.words) <= MAX_NEAR_WORDS:
            raise QueryError(f"Near takes 1 to {MAX_NEAR_WORDS} words, got {len(query.words)}")
        if query.distance < 0:
            raise QueryError(f"Near needs a distance of at least 0, got {query.distance}")
