"""Find the occurrences of a phrase in one document."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence

_FEW = 64  # up to so many words, sets are quicker than bits


def grouped(words: Iterable[tuple[int, str]]) -> dict[str, list[int]]:
    """The places of each word of a phrase, from what ``phrase_words`` gives."""
    places: dict[str, list[int]] = {}
    for place, word in words:
        places.setdefault(word, []).append(place)
    return places


def occurrences(places: Mapping[str, Sequence[int]], positions: Mapping[str, Sequence[int]]) -> list[int]:
    """Where place 0 of the phrase lies in each of its occurrences, ascending.

    ``positions`` has the ascending positions of every word. A long phrase in a long document is matched
    with integers that have a bit for each position. Only stretches with as many words as the phrase has
    are looked at, which keeps these integers short even if the values are far apart.
    """
    if any(len(positions[word]) < len(offsets) for word, offsets in places.items()):
        return []
    rarest = min(places, key=lambda word: len(positions[word]))
    starts = {position - places[rarest][0] for position in positions[rarest]}
    count = sum(map(len, places.values()))
    if count <= _FEW:
        for word, offsets in places.items():
            here = set(positions[word])
            for offset in offsets:
                starts = {start for start in starts if start + offset in here}
        return sorted(starts)
    reach = max(offsets[-1] for offsets in places.values())
    taken = sorted(set().union(*(positions[word] for word in places)))
    likely = [
        start
        for start in sorted(starts)
        if bisect_right(taken, start + reach) - bisect_left(taken, start) >= count
    ]
    found: list[int] = []
    for group in _stretches(likely, reach):
        first, last = group[0], group[-1] + reach
        alive = _bits(group, first)
        for word, offsets in places.items():
            all_here = positions[word]
            bits = _bits(all_here[bisect_left(all_here, first) : bisect_right(all_here, last)], first)
            for offset in offsets:
                alive &= bits >> offset
            if not alive:
                break
        found.extend(_numbers(alive, first))
    return found


def covered(places: Mapping[str, Sequence[int]], starts: Sequence[int]) -> Collection[int]:
    """The positions of the words in the occurrences that begin at ``starts``."""
    offsets = [offset for each in places.values() for offset in each]
    if len(offsets) <= _FEW:
        return {start + offset for start in starts for offset in offsets}
    found: list[int] = []
    for group in _stretches(starts, max(offsets)):
        begun, bits = _bits(group, group[0]), 0
        for offset in offsets:
            bits |= begun << offset
        found.extend(_numbers(bits, group[0]))
    return found


def _stretches(starts: Sequence[int], reach: int) -> Iterator[Sequence[int]]:
    """Split ascending starts where an occurrence ends before the next one begins."""
    begin = 0
    for index in range(1, len(starts) + 1):
        if index == len(starts) or starts[index] > starts[index - 1] + reach:
            yield starts[begin:index]
            begin = index


def _bits(numbers: Sequence[int], first: int) -> int:
    """An integer with bit n - first set for each of the ascending numbers n."""
    if not numbers:
        return 0
    data = bytearray((numbers[-1] - first) // 8 + 1)
    for number in numbers:
        data[(number - first) >> 3] |= 1 << ((number - first) & 7)
    return int.from_bytes(data, "little")


def _numbers(bits: int, first: int) -> Iterator[int]:
    """The numbers that ``_bits`` made an integer from."""
    digits = bin(bits)[:1:-1]
    place = digits.find("1")
    while place >= 0:
        yield first + place
        place = digits.find("1", place + 1)
