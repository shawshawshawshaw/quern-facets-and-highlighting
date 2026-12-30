"""Count what lies in many ranges of numbers at once."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Hashable, Iterable, Sequence

from .api import Span


def bounds(span: Span, numbers: Sequence[int]) -> tuple[int, int]:
    """The slice of the ascending ``numbers`` that lies in ``span``."""
    low = 0 if span.low is None else bisect_left(numbers, span.low)
    high = len(numbers) if span.high is None else bisect_right(numbers, span.high)
    return low, max(low, high)


def count_distinct(points: Iterable[tuple[int, Hashable]], spans: Sequence[Span]) -> list[int]:
    """For each span, the number of different second members of the points whose number lies in it.

    The points are visited by ascending number. Of the points seen so far, only the last one of each
    second member counts; then the members with a point at or behind some place are the counting points
    from there on. A Fenwick tree adds those up, and each span is answered when the visit reaches its end.
    """
    groups: dict[int, list[Hashable]] = {}
    for number, member in points:
        groups.setdefault(number, []).append(member)
    numbers = sorted(groups)
    ending: dict[int, list[tuple[int, int]]] = {}  # end of a slice: (its start, index of the span)
    counts = [0] * len(spans)
    for index, span in enumerate(spans):
        low, high = bounds(span, numbers)
        if low < high:
            ending.setdefault(high, []).append((low, index))
    tree = [0] * (len(numbers) + 1)
    last: dict[Hashable, int] = {}
    for place, number in enumerate(numbers, 1):
        gained = 0
        for member in groups[number]:
            before = last.get(member, 0)
            if before == place:
                continue
            last[member] = place
            gained += 1
            while 0 < before < len(tree):
                tree[before] -= 1
                before += before & -before
        at = place
        while at < len(tree):
            tree[at] += gained
            at += at & -at
        for low, index in ending.get(place, ()):
            total = len(last)
            while low:
                total -= tree[low]
                low -= low & -low
            counts[index] = total
    return counts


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
