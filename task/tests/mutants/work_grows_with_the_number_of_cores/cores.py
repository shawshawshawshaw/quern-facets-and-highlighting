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
    # Digits of the gain: the score, then minus the number of cores, then minus the length.
    length = sum(mark.end - mark.start for mark in marks) + 1
    length += sum(b.start - a.end for a, b in pairwise(marks) if a.value == b.value)
    unit = length * (len(marks) + 1)
    candidates = _candidates(marks, boosts, size, unit, length)
    return [
        Core(first, behind - 1, (gain + length - 1) // unit + 1)
        for first, behind, gain in _layers(candidates, count)
    ]


def _candidates(
    marks: Sequence[Mark], boosts: Sequence[int], size: int, unit: int, length: int
) -> Candidates:
    found: Candidates = [[] for _ in marks]
    upcoming: list[tuple[int, int]] = []  # (next mark with the clause, clause), nearest first
    for index in range(len(marks) - 1, -1, -1):
        mark = marks[index]
        here = mark.clauses
        upcoming = [(index, clause) for clause in here] + [
            entry for entry in upcoming if entry[1] not in here and marks[entry[0]].value == mark.value
        ]
        options = found[index]
        score = 0
        for place, (last, clause) in enumerate(upcoming):
            extent = marks[last].end - mark.start
            if extent > size:
                del upcoming[place:]  # too far from the earlier marks as well
                break
            score += boosts[clause]
            if place + 1 == len(upcoming) or upcoming[place + 1][0] != last:
                options.append((last + 1, score * unit - length - extent))
    return found


def _layers(candidates: Candidates, count: int) -> list[tuple[int, int, int]]:
    size = len(candidates)
    layers = [[0] * (size + 1)]
    while len(layers) <= count:
        before, best = layers[-1], [0] * (size + 1)
        for index in range(size - 1, -1, -1):
            best[index] = best[index + 1]
            for behind, gain in candidates[index]:
                best[index] = max(best[index], gain + before[behind])
        if best == before:
            break
        layers.append(best)
    chosen, index = [], 0
    for before, best in zip(layers[-2::-1], layers[:0:-1], strict=True):
        while not any(gain + before[behind] == best[index] for behind, gain in candidates[index]):
            index += 1
        behind, gain = next((b, g) for b, g in candidates[index] if g + before[b] == best[index])
        chosen.append((index, behind, gain))
        index = behind
    return chosen
