"""Find the positions that take part in a match of a Near query."""

from __future__ import annotations

from collections.abc import Sequence


class _Window:
    """A set of positions in which as many words as possible have a position of their own."""

    def __init__(self, words: int, stands: Sequence[Sequence[int]]) -> None:
        self.stands = stands  # for each item, the words that it can serve
        self.item_of: list[int] = [-1] * words
        self.word_of: dict[int, int] = {}
        self.spare: list[list[int]] = [[] for _ in range(words)]  # for each word, items without one
        self.open = words

    def add(self, item: int) -> None:
        """Serve one more word with ``item``, moving others over if that is needed."""
        if self.open:
            came_from: dict[int, tuple[int, int]] = {}  # word: (item that can take it over, its old word)
            queue = [(item, -1)]
            for mover, old in queue:
                for word in self.stands[mover]:
                    if word in came_from:
                        continue
                    came_from[word] = (mover, old)
                    holder = self.item_of[word]
                    if holder < 0:
                        self.open -= 1
                        while word >= 0:
                            mover, word_before = came_from[word]
                            self.item_of[word], self.word_of[mover] = mover, word
                            word = word_before
                        return
                    queue.append((holder, word))
        for word in self.stands[item]:
            self.spare[word].append(item)

    def remove(self, item: int, first: int) -> None:
        """Take ``item`` out; items before ``first`` are gone already."""
        word = self.word_of.pop(item, -1)
        if word < 0:
            return
        self.item_of[word] = -1
        # Look for a chain of words: each takes the item of the next, and the last takes a spare one.
        came_from = {word: -1}
        queue = [word]
        for wanted in queue:
            spare = self.spare[wanted]
            while spare and (spare[-1] < first or spare[-1] in self.word_of):
                spare.pop()
            if spare:
                item = spare.pop()
                while wanted >= 0:
                    freed = self.item_of[wanted]
                    self.item_of[wanted], self.word_of[item] = item, wanted
                    item, wanted = freed, came_from[wanted]
                return
            for other, holder in enumerate(self.item_of):
                if holder >= 0 and other not in came_from and wanted in self.stands[holder]:
                    came_from[other] = wanted
                    queue.append(other)
        self.open += 1


def witnessed(
    positions: Sequence[int], stands: Sequence[Sequence[int]], words: int, distance: int
) -> list[int]:
    """The indices of the positions that belong to at least one witness, ascending.

    ``positions`` ascend, and ``stands[i]`` lists the words that position i can serve, at least one. If
    every word can have a position of its own within a window, every position in the window belongs to a
    witness: it can take the place of the position that one of its words has. So it is enough to know
    which windows are complete, and those that end at a position and reach back as far as ``distance``
    allows contain all others.
    """
    last: dict[int, int] = {}
    found: list[int] = []
    first = reported = 0
    for index, position in enumerate(positions):
        while positions[first] < position - distance:
            first += 1
        for word in stands[index]:
            last[word] = index
        if len(last) == words and min(last.values()) >= first:
            found.extend(range(max(first, reported), index + 1))
            reported = index + 1
    return found
