"""A small query language. ``README.md`` describes it for users.

::

    query    = clause { space clause }
    clause   = [ "+" | "-" | "#" ] atom
    atom     = "(" query ")" | [ field ":" ] value
    value    = leaf [ "^" boost ] | "[" bound " TO " bound "]"
    leaf     = word | word "*" | '"' phrase '"' | "near/" distance "(" words ")"

``+`` puts a clause into ``must``, ``-`` into ``must_not``, ``#`` into ``filter``; a clause without one goes
into ``should``. Text is taken as it is written: nothing is lowercased here.
"""

from __future__ import annotations

import re

from .api import Bool, Near, Phrase, Prefix, Query, QueryError, Range, Term

MAX_DEPTH = 50
MAX_BOOST = 1000

_SPACE = re.compile(r"\s*")
_FIELD = re.compile(r'([^\s()\[\]"^:]+):')
_WORD = re.compile(r'[^\s()\[\]"^]+')
_PHRASE = re.compile(r'"([^"]*)"')
_NEAR = re.compile(r"near/([0-9]+)\(([^()]*)\)")
_BROKEN_NEAR = re.compile(r"near/[^\s()]*\(")
_RANGE = re.compile(r"\[\s*(\*|-?[0-9]+)\s+TO\s+(\*|-?[0-9]+)\s*\]")
_BOOST = re.compile(r"\^([0-9]+)")


def parse_query(text: str, default_field: str) -> Query:
    """The query that ``text`` describes; a value without ``field:`` asks ``default_field``.

    Raises ``QueryError`` for a syntax error. Whether the fields exist is checked when the query is used.
    """
    parser = _Parser(text, default_field)
    query = parser.sequence(0)
    if not parser.at_end():
        raise parser.error("unbalanced ')'")
    return query


class _Parser:
    """A recursive descent over the query text."""

    def __init__(self, text: str, default_field: str) -> None:
        self._text = text
        self._default_field = default_field
        self._at = 0

    def error(self, message: str) -> QueryError:
        return QueryError(f"{message} at position {self._at} of {self._text!r}")

    def at_end(self) -> bool:
        return self._at >= len(self._text)

    def sequence(self, depth: int) -> Query:
        """Clauses up to the end of the text or a closing parenthesis."""
        clauses: dict[str, list[Query]] = {"": [], "+": [], "-": [], "#": []}
        count = 0
        self._skip_space()
        while not self.at_end() and self._peek() != ")":
            modifier = ""
            if self._peek() in ("+", "-", "#"):
                modifier = self._peek()
                self._at += 1
            clauses[modifier].append(self._atom(depth))
            count += 1
            if not self.at_end() and self._peek() != ")" and not self._skip_space():
                raise self.error("expected a space")
        if not count:
            raise self.error("expected a clause")
        # A single plain clause means the same with and without a Bool around it.
        if count == 1 and clauses[""]:
            return clauses[""][0]
        return Bool(
            must=tuple(clauses["+"]),
            should=tuple(clauses[""]),
            must_not=tuple(clauses["-"]),
            filter=tuple(clauses["#"]),
        )

    def _atom(self, depth: int) -> Query:
        if self._peek() == "(":
            if depth >= MAX_DEPTH:
                raise self.error("too many nested parentheses")
            self._at += 1
            query = self.sequence(depth + 1)
            if self._peek() != ")":
                raise self.error("missing ')'")
            self._at += 1
            return query
        field = self._default_field
        named = self._match(_FIELD)
        if named:
            field = named.group(1)
        return self._value(field)

    def _value(self, field: str) -> Query:
        opening = self._peek()
        if opening == "[":
            return self._range(field)
        if opening == '"':
            phrase = self._match(_PHRASE)
            if not phrase:
                raise self.error("missing closing quote")
            return Phrase(field, phrase.group(1), self._boost())
        near = self._match(_NEAR)
        if near:
            distance, words = int(near.group(1)), tuple(near.group(2).split())
            return Near(field, words, distance, self._boost())
        if _BROKEN_NEAR.match(self._text, self._at):
            raise self.error("expected near/DISTANCE(word ...)")
        word = self._match(_WORD)
        if not word:
            raise self.error("expected a word")
        text = word.group()
        if text.endswith("*"):
            return Prefix(field, text[:-1], self._boost())
        return Term(field, text, self._boost())

    def _range(self, field: str) -> Range:
        bounds = self._match(_RANGE)
        if not bounds:
            raise self.error("expected [LOW TO HIGH]")
        low, high = (None if bound == "*" else int(bound) for bound in bounds.groups())
        return Range(field, low, high)

    def _boost(self) -> int:
        if self._peek() != "^":
            return 1
        boost = self._match(_BOOST)
        if not boost or not 1 <= int(boost.group(1)) <= MAX_BOOST:
            raise self.error(f"a boost is a whole number from 1 to {MAX_BOOST}")
        return int(boost.group(1))

    def _peek(self) -> str:
        return self._text[self._at : self._at + 1]

    def _match(self, pattern: re.Pattern[str]) -> re.Match[str] | None:
        """Match ``pattern`` here and move past it."""
        found = pattern.match(self._text, self._at)
        if found:
            self._at = found.end()
        return found

    def _skip_space(self) -> bool:
        start = self._at
        self._match(_SPACE)
        return self._at > start
