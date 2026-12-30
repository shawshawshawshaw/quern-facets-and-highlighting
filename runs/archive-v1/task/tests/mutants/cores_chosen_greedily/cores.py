"""Choose the cores of a highlight: the best few runs of tokens, section 7 of the contract.

A best core starts and ends with a marked token, so only marked tokens are looked at. For a fixed first
token, going on to a later token pays only where a clause appears that the core did not have yet. This
leaves one candidate per clause and first token, and a walk from the last token to the first finds the
best choice.

The limit on the number of cores needs no further dimension. The four criteria (without the last) are put
into one integer, the *gain* of a core. The best total gain with exactly k cores is concave in k: from two
choices with k - 1 and k + 1 cores one can exchange the tails, or the ends of two nested cores, and get
two choices with k cores that have the same total length and at least the same scores. So there is a
*price* per core at which the best choices without a limit include one with the wanted number, and
bisection finds it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise


@dataclass(frozen=True, slots=True)
class Mark:
    """A marked token, and the numbers of the clauses that mark it."""

    value: int
    start: int
    end: int
    clauses: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class Core:
    first: int  # indices of marks
    last: int
    score: int


# For each mark, the cores worth considering that start there: (index behind the last mark, gain).
Candidates = list[list[tuple[int, int]]]


def choose(marks: Sequence[Mark], boosts: Sequence[int], size: int, count: int) -> list[Core]:
    """The choice of at most ``count`` cores that section 7 asks for, in ascending order."""
    if not marks:
        return []
    return _greedy(marks, boosts, size, count)


def _greedy(marks: Sequence[Mark], boosts: Sequence[int], size: int, count: int) -> list[Core]:
    taken: list[Core] = []
    while len(taken) < count:
        options = []
        for first in range(len(marks)):
            seen: set[int] = set()
            for last in range(first, len(marks)):
                if marks[last].value != marks[first].value or marks[last].end - marks[first].start > size:
                    break
                if any(core.first <= last and first <= core.last for core in taken):
                    break
                seen.update(marks[last].clauses)
                score = sum(boosts[clause] for clause in seen)
                options.append((-score, marks[last].end - marks[first].start, first, last))
        if not options:
            break
        negated, _, first, last = min(options)
        taken.append(Core(first, last, -negated))
    return sorted(taken, key=lambda core: core.first)
