"""Count what lies in many ranges of numbers at once."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Collection, Hashable, Iterable, Mapping, Sequence

from .api import Span


def bounds(span: Span, numbers: Sequence[int]) -> tuple[int, int]:
    """The slice of the ascending ``numbers`` that lies in ``span``."""
    low = 0 if span.low is None else bisect_left(numbers, span.low)
    high = len(numbers) if span.high is None else bisect_right(numbers, span.high)
    return low, max(low, high)


def count_distinct(
    fields: Sequence[Collection[int]], members: Sequence[Iterable[Hashable]], spans: Sequence[Span]
) -> list[int]:
    """For each span, the number of different members of the documents that have a number in it.

    ``fields`` has the numbers of each document and ``members`` its members. The numbers are visited in
    ascending order. A member counts at the last one of its numbers seen so far; then the members with a
    number at or behind some place are those that count from there on. A Fenwick tree adds them up, and each
    span is answered when the visit reaches its end.
    """
    numbers = sorted(set().union(*fields))
    ending: dict[int, list[tuple[int, int]]] = {}  # end of a slice: (its start, index of the span)
    counts = [0] * len(spans)
    for index, span in enumerate(spans):
        low, high = bounds(span, numbers)
        if low < high:
            ending.setdefault(high, []).append((low, index))
    tree = [0] * (len(numbers) + 1)
    moves = _moves(fields, members, {number: place for place, number in enumerate(numbers, 1)})
    seen = 0
    for place in range(1, len(tree)):
        gained = 0
        for before, amount in moves.get(place, {}).items():
            gained += amount
            if not before:
                seen += amount
            while 0 < before < len(tree):
                tree[before] -= amount
                before += before & -before
        at = place
        while at < len(tree):
            tree[at] += gained
            at += at & -at
        for low, index in ending.get(place, ()):
            total = seen
            while low:
                total -= tree[low]
                low -= low & -low
            counts[index] = total
    return counts


def _moves(
    fields: Sequence[Collection[int]], members: Sequence[Iterable[Hashable]], place_of: Mapping[int, int]
) -> dict[int, dict[int, int]]:
    """How many members get to each place from each earlier place; from 0 at their first number.

    Members of the same documents move together. All members whose document with the most numbers is the
    same first move as if they had no other, which is then corrected at the numbers that they do have from
    others. So a document with many numbers and many members does not need a step for each pair of them.
    """
    owners: dict[Hashable, list[int]] = {}
    for index, group in enumerate(members):
        if fields[index]:
            for member in dict.fromkeys(group):
                owners.setdefault(member, []).append(index)
    moves: dict[int, dict[int, int]] = {}

    def move(before: int, place: int, amount: int) -> None:
        found = moves.setdefault(place, {})
        found[before] = found.get(before, 0) + amount

    places: dict[int, list[int]] = {}  # of the documents that are the largest of some member
    together: dict[int, int] = {}
    for documents, amount in Counter(map(tuple, owners.values())).items():
        largest = max(documents, key=lambda index: len(fields[index]))
        together[largest] = together.get(largest, 0) + amount
        own = places.get(largest)
        if own is None:
            own = places[largest] = sorted({place_of[number] for number in fields[largest]})
        if len(documents) == 1:
            continue
        others = {place_of[number] for index in documents if index != largest for number in fields[index]}
        last = gap = -1
        for place in sorted(others):
            behind = bisect_left(own, place)
            if behind < len(own) and own[behind] == place:
                continue
            if behind != gap:
                last, gap = own[behind - 1] if behind else 0, behind
            move(last, place, amount)
            if behind < len(own):
                move(last, own[behind], -amount)
                move(place, own[behind], amount)
            last = place
    for largest, amount in together.items():
        before = 0
        for place in places[largest]:
            move(before, place, amount)
            before = place
    return moves


class Cover:
    """The numbers that lie in at least one of some spans."""

    def __init__(self, spans: Iterable[Span]) -> None:
        self.starts: list[int | float] = []
        self.ends: list[int | float] = []
        infinity = float("inf")
        edges = (
            (-infinity if span.low is None else span.low, infinity if span.high is None else span.high)
            for span in spans
        )
        for low, high in sorted(edges):
            if low >= high or (self.ends and high <= self.ends[-1]):
                continue
            if self.ends and low <= self.ends[-1]:
                self.ends[-1] = high
            else:
                self.starts.append(low)
                self.ends.append(high)

    def __contains__(self, number: int) -> bool:
        place = bisect_right(self.starts, number)
        return place > 0 and number < self.ends[place - 1]
