"""The writable side of quern: a buffer of new documents and a list of segments.

The state of an index is the documents of the segments, in the order of the segments, followed by those of
the buffer. Replacing a document deletes the old one and appends the new one to the buffer, and merges only
ever join neighbouring segments, so this order is always the order of the ``add`` calls.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence

from . import storage
from .api import Config, DocumentError, Fields, FormatError, Schema
from .documents import Analyzed, Document, analyze, copy_schema
from .searcher import Searcher
from .segment import Segment, SegmentView


class _Slot:
    """A segment of the index with the flags of its deleted documents."""

    __slots__ = ("count", "live", "segment")

    def __init__(self, segment: Segment) -> None:
        self.segment = segment
        self.live = bytearray(b"\x01") * len(segment.documents)
        self.count = len(segment.documents)  # live documents

    def view(self) -> SegmentView:
        return SegmentView(self.segment, bytes(self.live))

    def delete(self, doc: int) -> None:
        self.live[doc] = 0
        self.count -= 1


def _merge_start(sizes: Sequence[int], factor: int) -> int:
    """Where the run of segments to merge begins.

    The run always has the two newest segments and reaches further back as long as the next older segment is
    not much larger than the run, so large old segments are rewritten rarely. With a small merge ``factor``
    there are few segments to grow through, and the run takes in larger ones sooner.
    """
    reach = max(1, 16 // max(factor, 1))
    start = len(sizes) - 2
    total = sizes[-1] + sizes[-2]
    while start > 0 and sizes[start - 1] <= reach * total:
        start -= 1
        total += sizes[start]
    return start


class Index:
    """A full-text index in memory.

    Documents are collected in a buffer; a full buffer becomes a segment, and when there are more segments
    than ``config.merge_factor``, neighbouring ones are merged. None of this changes what a search returns.
    """

    def __init__(self, schema: Schema, config: Config = Config()) -> None:  # noqa: B008 - Config is frozen
        self._schema = copy_schema(schema)
        self._config = config
        self._buffer: dict[str, Analyzed] = {}
        self._slots: list[_Slot] = []
        self._locations: dict[str, tuple[_Slot, int]] = {}  # documents that are in a segment

    @property
    def schema(self) -> Schema:
        """A copy of the schema of the index."""
        return copy_schema(self._schema)

    def add(self, key: str, fields: Fields) -> None:
        """Store a document at the end of the state, in place of an older one with the same key.

        Raises ``DocumentError``, and changes nothing, if the fields do not fit the schema.
        """
        analyzed = analyze(self._schema, key, fields)
        self.delete(key)
        self._buffer[key] = analyzed
        if len(self._buffer) >= self._config.buffer_docs:
            self.flush()

    def delete(self, key: str) -> bool:
        """Remove the document ``key``; say whether there was one."""
        if self._buffer.pop(key, None) is not None:
            return True
        location = self._locations.pop(key, None)
        if location is None:
            return False
        slot, doc = location
        slot.delete(doc)
        return True

    def flush(self) -> None:
        """Turn the buffer into a segment, then merge while there are too many segments."""
        self._seal()
        # A single segment cannot be merged with another one, whatever the configuration says.
        factor = self._config.merge_factor
        while len(self._slots) > max(factor, 1):
            self._merge_from(_merge_start([slot.count for slot in self._slots], factor))

    def merge(self) -> None:
        """Turn the buffer and all segments into one segment without deleted documents."""
        self._seal()
        if self._slots:
            self._merge_from(0)

    def segment_count(self) -> int:
        """The number of segments; the buffer is not one of them."""
        return len(self._slots)

    def searcher(self) -> Searcher:
        """A searcher for the documents as they are now."""
        views = [slot.view() for slot in self._slots]
        if self._buffer:
            views.append(SegmentView.whole(Segment.build(list(self._buffer.values()))))
        return Searcher(self._schema, views)

    def save(self, path: str) -> None:
        """Write the state to ``path``. An existing file is replaced as a whole or not at all."""
        documents = ((document.key, document.values) for document in self._documents())
        storage.write(path, self._schema, documents)

    @classmethod
    def load(cls, path: str, config: Config = Config()) -> Index:  # noqa: B008 - Config is frozen
        """Read an index that ``save`` has written.

        Raises ``FormatError`` if the file is not a saved index and ``OSError`` if it cannot be read.
        """
        schema, documents = storage.read(path)
        index = cls(schema, config)
        for key, fields in documents:
            try:
                index.add(key, fields)
            except DocumentError as error:
                raise FormatError(f"{path}: document {key!r}: {error}") from error
        index.flush()
        return index

    def _documents(self) -> Iterator[Document]:
        """The documents of the state, in order."""
        for slot in self._slots:
            for doc, alive in enumerate(slot.live):
                if alive:
                    yield slot.segment.documents[doc]
        for analyzed in self._buffer.values():
            yield analyzed.document

    def _seal(self) -> None:
        if not self._buffer:
            return
        slot = _Slot(Segment.build(list(self._buffer.values())))
        self._slots.append(slot)
        self._locate(slot)
        self._buffer.clear()

    def _merge_from(self, start: int) -> None:
        """Replace the segments from ``start`` on by one, or by none if they have no live document."""
        segment = Segment.merge([slot.view() for slot in self._slots[start:]])
        del self._slots[start:]
        if segment.documents:
            slot = _Slot(segment)
            self._slots.append(slot)
            self._locate(slot)

    def _locate(self, slot: _Slot) -> None:
        for doc, document in enumerate(slot.segment.documents):
            self._locations[document.key] = (slot, doc)
