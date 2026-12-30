"""Splitting text into tokens.

A token is a maximal run of characters for which ``str.isalnum()`` is true. Its offsets refer to the text as
it was given; its word is the run in lower case. Offsets are never taken from a lowered copy of the text,
because lowering a string can change its length.
"""

from __future__ import annotations

import re
from collections.abc import Set
from typing import NamedTuple

# ``\w`` is ``str.isalnum()`` or the underscore, so this is exactly the alphanumeric runs.
_RUN = re.compile(r"[^\W_]+")


class Token(NamedTuple):
    """One word of a text value."""

    start: int
    end: int
    word: str


def tokenize(text: str) -> list[Token]:
    """The tokens of ``text`` from left to right."""
    return [Token(match.start(), match.end(), match.group().lower()) for match in _RUN.finditer(text)]


def phrase_words(text: str, stopwords: Set[str]) -> list[tuple[int, str]]:
    """The words of a phrase with their places in it.

    Stopwords are left out, but the words after them keep their places, so that ``"state of the art"``
    asks for ``state`` and ``art`` three positions apart.
    """
    return [(place, token.word) for place, token in enumerate(tokenize(text)) if token.word not in stopwords]
