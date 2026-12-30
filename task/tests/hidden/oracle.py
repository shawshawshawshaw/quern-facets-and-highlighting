"""Test-side answers that stay fast on the large inputs of the work tests.

None of this is measured. ``selfcheck.py`` compares it with ``model.py`` on random small inputs.
"""

from __future__ import annotations

import math
from array import array
from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from itertools import combinations
from typing import Any

from model import Core, Doc, Token, check_field, check_query, nodes_of, phrase_words, terms_of, tokens_of
from quern.api import (
    AnyOf,
    Below,
    Bool,
    Bucket,
    Facet,
    Fragment,
    Near,
    Number,
    Phrase,
    Prefix,
    Query,
    Range,
    Ranges,
    Request,
    Schema,
    Selection,
    Span,
    Term,
    Text,
    Tree,
    Values,
)

# -- facets -------------------------------------------------------------------


def merged(spans: Sequence[Span]) -> list[tuple[float, float]]:
    result: list[tuple[float, float]] = []
    bounds = [(-math.inf if s.low is None else s.low, math.inf if s.high is None else s.high) for s in spans]
    for low, high in sorted(b for b in bounds if b[0] < b[1]):
        if result and low <= result[-1][1]:
            result[-1] = (result[-1][0], max(result[-1][1], high))
        else:
            result.append((low, high))
    return result


def covered(intervals: list[tuple[float, float]], x: int) -> bool:
    i = bisect_right(intervals, (x, math.inf)) - 1
    return i >= 0 and intervals[i][0] <= x < intervals[i][1]


def selector(selection: Selection) -> Callable[[list[Any]], bool]:
    if isinstance(selection, AnyOf):
        wanted = set(selection.values)
        return lambda values: any(v in wanted for v in values)
    if isinstance(selection, Below):
        nodes = set(selection.nodes)
        return lambda values: any(n in nodes for v in values for n in nodes_of(v))
    intervals = merged(selection.spans)
    return lambda values: any(covered(intervals, v) for v in values)


def label_of(request: Values | Tree, value: str) -> str | None:
    if isinstance(request, Values):
        return value
    if request.under == "":
        return value.split("/")[0]
    parts = value.split("/")
    depth = len(request.under.split("/"))
    if len(parts) <= depth or "/".join(parts[:depth]) != request.under:
        return None
    return "/".join(parts[: depth + 1])


def facets(
    matching: list[Doc], requests: Mapping[str, Request], selections: Mapping[str, Selection]
) -> dict[str, Facet]:
    failing: dict[str, set[int]] = {}
    for name, selection in selections.items():
        fit = selector(selection)
        failing[name] = {i for i, doc in enumerate(matching) if not fit(doc.get(name, []))}
    result = {}
    for name, request in requests.items():
        out: set[int] = set()
        for field, rejected in failing.items():
            if field != request.field:
                out |= rejected
        docs = [doc for i, doc in enumerate(matching) if i not in out]
        result[name] = facet(request, docs)
    return result


def facet(request: Request, docs: list[Doc]) -> Facet:
    distinct = request.distinct

    def measure(subset: Sequence[int] | set[int]) -> int:
        if distinct is None:
            return len(subset)
        return len({v for i in subset for v in docs[i].get(distinct, [])})

    if isinstance(request, Ranges):
        return range_facet(request, docs)
    holders: dict[str, set[int]] = {}
    labels: list[set[str]] = []
    for i, doc in enumerate(docs):
        found = {label_of(request, v) for v in doc.get(request.field, [])}
        labels.append({x for x in found if x is not None})
        for label in labels[-1]:
            holders.setdefault(label, set()).add(i)
    counted = [(label, measure(members)) for label, members in holders.items()]
    kept = sorted((x for x in counted if x[1] >= request.min_count), key=lambda x: (-x[1], x[0]))
    kept = kept[: request.limit]
    chosen = {label for label, _ in kept}
    return Facet(
        measure(range(len(docs))),
        tuple(Bucket(label, n) for label, n in kept),
        measure([i for i, own in enumerate(labels) if own - chosen]),
        measure([i for i, own in enumerate(labels) if not own]),
    )


def range_facet(request: Ranges, docs: list[Doc]) -> Facet:
    """Sets of documents are bit masks; a sparse table gives the union over a run of numbers."""
    masks: dict[int, int] = {}
    for i, doc in enumerate(docs):
        for x in doc.get(request.field, []):
            masks[x] = masks.get(x, 0) | (1 << i)
    numbers = sorted(masks)
    table = [[masks[x] for x in numbers]]
    step = 1
    while 2 * step <= len(numbers):
        last = table[-1]
        table.append([last[i] | last[i + step] for i in range(len(last) - step)])
        step *= 2
    groups: dict[str, int] = {}
    if request.distinct is not None:
        for i, doc in enumerate(docs):
            for g in doc.get(request.distinct, []):
                groups[g] = groups.get(g, 0) | (1 << i)

    def measure(mask: int) -> int:
        if request.distinct is None:
            return mask.bit_count()
        return sum(1 for members in groups.values() if members & mask)

    buckets = []
    for span in request.spans:
        a = 0 if span.low is None else bisect_left(numbers, span.low)
        b = len(numbers) if span.high is None else bisect_left(numbers, span.high)
        mask = 0
        if a < b:
            level = (b - a).bit_length() - 1
            mask = table[level][a] | table[level][b - (1 << level)]
        buckets.append(Bucket(span, measure(mask)))
    intervals = merged(request.spans)
    others = missing = 0
    for i, doc in enumerate(docs):
        values = doc.get(request.field, [])
        if not values:
            missing |= 1 << i
        elif not all(covered(intervals, x) for x in values):
            others |= 1 << i
    return Facet(measure((1 << len(docs)) - 1), tuple(buckets), measure(others), measure(missing))


# -- marks --------------------------------------------------------------------


def near_positions(terms: dict[int, set[str]], words: tuple[str, ...], distance: int) -> set[int]:
    """Slide a window; Hall's theorem tells whether a position of some type is part of a witness."""
    n = len(words)
    kinds: dict[frozenset[str], int] = {}
    typed: list[tuple[int, int]] = []
    for position in sorted(terms):
        key = frozenset(terms[position])
        kind = kinds.get(key)
        if kind is None:
            kind = 0
            for i, word in enumerate(words):
                prefix = word[:-1] if word.endswith("*") else None
                if any(t == word if prefix is None else t.startswith(prefix) for t in key):
                    kind |= 1 << i
            kinds[key] = kind
        if kind:
            typed.append((position, kind))
    of_kind: dict[int, list[int]] = {}
    for position, kind in typed:
        of_kind.setdefault(kind, []).append(position)
    order = sorted(of_kind)
    pointer = dict.fromkeys(order, 0)
    memo: dict[tuple[int, ...], list[int]] = {}
    counts = dict.fromkeys(order, 0)
    result: set[int] = set()

    def good_kinds() -> list[int]:
        state = tuple(min(counts[k], n) for k in order)
        found = memo.get(state)
        if found is None:
            found = memo[state] = [k for j, k in enumerate(order) if state[j] and usable(state, j)]
        return found

    def usable(state: tuple[int, ...], j: int) -> bool:
        left = list(state)
        left[j] -= 1
        return any(order[j] >> i & 1 and hall(left, [w for w in range(n) if w != i]) for i in range(n))

    def hall(left: list[int], rest: list[int]) -> bool:
        for size in range(1, len(rest) + 1):
            for subset in combinations(rest, size):
                mask = sum(1 << w for w in subset)
                if sum(c for k, c in zip(order, left, strict=True) if k & mask) < size:
                    return False
        return True

    end = 0
    for start, (low, kind) in enumerate(typed):
        while end < len(typed) and typed[end][0] <= low + distance:
            counts[typed[end][1]] += 1
            end += 1
        for good in good_kinds():
            positions = of_kind[good]
            at = pointer[good]
            while at < len(positions) and positions[at] < low:
                at += 1
            while at < len(positions) and positions[at] <= low + distance:
                result.add(positions[at])
                at += 1
            pointer[good] = at
        counts[kind] -= 1
        assert start < end
    return result


class Marker:
    """Which queries match one document, and which positions they mark."""

    def __init__(self, schema: Schema, doc: Doc) -> None:
        self.schema = schema
        self.doc = doc
        self.cache: dict[str, tuple[list[Token], dict[int, set[str]], dict[str, set[int]], list[str]]] = {}

    def field(self, name: str) -> tuple[list[Token], dict[int, set[str]], dict[str, set[int]], list[str]]:
        found = self.cache.get(name)
        if found is None:
            kind = self.schema.fields[name]
            if isinstance(kind, Text):
                tokens = tokens_of(self.doc.get(name, []), kind.gap)
                terms = terms_of(self.schema, tokens)
            else:
                tokens = []
                terms = {i: {v} for i, v in enumerate(self.doc.get(name, []))}
            where: dict[str, set[int]] = {}
            for position, here in terms.items():
                for term in here:
                    where.setdefault(term, set()).add(position)
            found = self.cache[name] = (tokens, terms, where, sorted(where))
        return found

    def positions(self, query: Query) -> set[int]:
        assert isinstance(query, Term | Prefix | Phrase | Near)
        _, terms, where, vocabulary = self.field(query.field)
        if isinstance(query, Term):
            return where.get(query.text, set())
        if isinstance(query, Prefix):
            result: set[int] = set()
            for term in vocabulary[bisect_left(vocabulary, query.text) :]:
                if not term.startswith(query.text):
                    break
                result |= where[term]
            return result
        if isinstance(query, Near):
            return near_positions(terms, query.words, query.distance)
        words = phrase_words(self.schema, query.text)
        if not words:
            return set()
        starts = {p - words[0][1] for p in where.get(words[0][0], ())}
        for word, q in words[1:]:
            have = where.get(word, set())
            starts = {s for s in starts if s + q in have}
        return {s + q for s in starts for _, q in words}

    def matches(self, query: Query) -> bool:
        if isinstance(query, Term | Prefix | Phrase | Near):
            return bool(self.positions(query))
        if isinstance(query, Range):
            return any(
                (query.low is None or query.low <= x) and (query.high is None or x <= query.high)
                for x in self.doc.get(query.field, [])
            )
        assert isinstance(query, Bool)
        if not all(self.matches(q) for q in (*query.must, *query.filter)):
            return False
        if any(self.matches(q) for q in query.must_not):
            return False
        if not query.must and not query.filter and query.should:
            return any(self.matches(q) for q in query.should)
        return True

    def clauses(self, query: Query, name: str) -> list[Query]:
        found: dict[Query, None] = {}

        def visit(q: Query) -> None:
            if isinstance(q, Bool):
                for sub in (*q.must, *q.should):
                    if self.matches(sub):
                        visit(sub)
            elif not isinstance(q, Range) and q.field == name:
                found[q] = None

        visit(query)
        return list(found)


# -- cores and fragments ------------------------------------------------------

Marked = tuple[int, int, int, int]  # value index, start, end, bit mask of clauses


def best_cores(marked: list[Marked], boosts: list[int], size: int, count: int) -> list[tuple[Core, int]]:
    """A best core starts and ends at a marked token, and ends where a clause shows up first."""
    m = len(marked)
    following = []
    for c in range(len(boosts)):
        after = [m] * (m + 1)
        for i in range(m - 1, -1, -1):
            after[i] = i if marked[i][3] >> c & 1 else after[i + 1]
        following.append(after)
    k1, k2 = 10**9, 10**16
    options: list[list[tuple[int, int, int]]] = []  # one past the last, gain, score
    for a in range(m):
        value, start, _, _ = marked[a]
        found = []
        seen = score = 0
        for b in sorted({after[a] for after in following} - {m}):
            last = marked[b]
            if last[0] != value or last[2] - start > size:
                break
            new = last[3] & ~seen
            seen |= new
            score += sum(x for c, x in enumerate(boosts) if new >> c & 1)
            found.append((b + 1, score * k2 - k1 - (last[2] - start), score))
        options.append(found)

    def layer(previous: list[int] | None) -> tuple[list[int], array[int]]:
        current = [0] * (m + 1)
        choice = array("i", [-1]) * m
        rest = current if previous is None else previous
        for i in range(m - 1, -1, -1):
            best, taken = None, -1
            for after, gain, _ in options[i]:
                value = gain + rest[after]
                if best is None or value > best:
                    best, taken = value, after
            if best is not None and best >= current[i + 1]:
                current[i], choice[i] = best, taken
            else:
                current[i] = current[i + 1]
        return current, choice

    def walk(layers: list[array[int]], limit: int) -> list[tuple[Core, int]]:
        result = []
        i, k = 0, limit
        while i < m and k > 0:
            after = layers[min(k, len(layers)) - 1][i]
            if after < 0:
                i += 1
                continue
            score = next(s for end, _, s in options[i] if end == after)
            result.append(((marked[i][0], marked[i][1], marked[after - 1][2]), score))
            i, k = after, k - 1
        return result

    unlimited = walk([layer(None)[1]], m + 1) if m else []
    if len(unlimited) <= count:
        return unlimited
    values = [0] * (m + 1)
    layers = []
    for _ in range(count):
        values, choice = layer(values)
        layers.append(choice)
    return walk(layers, count)


def fragments(
    tokens: list[Token], marked: Sequence[Marked], cores: list[tuple[Core, int]], size: int
) -> list[Fragment]:
    spans: dict[int, tuple[list[int], list[int]]] = {}
    for value, start, end, _, _ in tokens:
        starts, ends = spans.setdefault(value, ([], []))
        starts.append(start)
        ends.append(end)
    keys = [(v, s) for v, s, _, _ in marked]
    result: list[Fragment] = []
    for number, ((value, core_start, core_end), score) in enumerate(cores):
        starts, ends = spans[value]
        low = core_start - (size - (core_end - core_start)) // 2
        if result and result[-1].value == value:
            low = max(low, result[-1].end + 1)
        start = starts[bisect_left(starts, low)]
        high = start + size
        if number + 1 < len(cores) and cores[number + 1][0][0] == value:
            high = min(high, cores[number + 1][0][1] - 1)
        end = ends[bisect_right(ends, high) - 1]
        marks = []
        i = bisect_left(keys, (value, start))
        while i < len(marked) and marked[i][0] == value and marked[i][2] <= end:
            marks.append((marked[i][1], marked[i][2]))
            i += 1
        result.append(Fragment(value, start, end, tuple(marks), score))
    return result


class Highlighting:
    """Everything about one highlight call that does not depend on ``size`` and ``count``."""

    def __init__(self, schema: Schema, doc: Doc | None, query: Query, name: str) -> None:
        check_query(schema, query)
        check_field(schema, name, Text)
        self.tokens: list[Token] = []
        self.marked: list[Marked] = []
        self.boosts: list[int] = []
        self.c = 0
        if doc is None:
            return
        marker = Marker(schema, doc)
        if not marker.matches(query):
            return
        self.tokens = marker.field(name)[0]
        masks: dict[int, int] = {}
        for clause in marker.clauses(query, name):
            assert isinstance(clause, Term | Prefix | Phrase | Near)
            positions = marker.positions(clause)
            if not positions:
                continue
            bit = 1 << len(self.boosts)
            self.boosts.append(clause.boost)
            for position in positions:
                masks[position] = masks.get(position, 0) | bit
        self.c = len(self.boosts)
        self.marked = [(v, s, e, masks[p]) for v, s, e, _, p in self.tokens if p in masks]

    def fragments(self, size: int, count: int) -> list[Fragment]:
        return fragments(self.tokens, self.marked, best_cores(self.marked, self.boosts, size, count), size)


def highlight(
    schema: Schema, doc: Doc | None, query: Query, name: str, size: int, count: int
) -> list[Fragment]:
    return Highlighting(schema, doc, query, name).fragments(size, count)


# -- the variables of section 8 -----------------------------------------------


def walk_query(query: Query) -> list[Query]:
    found = [query]
    if isinstance(query, Bool):
        for sub in (*query.must, *query.should, *query.must_not, *query.filter):
            found.extend(walk_query(sub))
    return found


def highlight_shape(schema: Schema, doc: Doc, query: Query) -> tuple[int, int, int]:
    """t, u and g. A pair of g is a term at a token or value and a leaf or word of the same field."""
    marker = Marker(schema, doc)
    t = 0
    frequencies: dict[str, Counter[str]] = {}
    for name, values in doc.items():
        t += len(values)
        if isinstance(schema.fields[name], Text):
            t += len(marker.field(name)[0])
        if not isinstance(schema.fields[name], Number):
            terms = marker.field(name)[1]
            frequencies[name] = Counter(term for found in terms.values() for term in found)
            t += frequencies[name].total()
    u = g = 0
    sizes: dict[tuple[str, str, bool], int] = {}

    def holders(name: str, text: str, prefix: bool) -> int:
        key = (name, text, prefix)
        if key not in sizes:
            found = frequencies.get(name, Counter())
            if prefix:
                sizes[key] = sum(n for term, n in found.items() if term.startswith(text))
            else:
                sizes[key] = found[text]
        return sizes[key]

    for q in walk_query(query):
        u += 1
        if isinstance(q, Term):
            g += holders(q.field, q.text, False)
        elif isinstance(q, Prefix):
            g += holders(q.field, q.text, True)
        elif isinstance(q, Phrase):
            words = phrase_words(schema, q.text)
            u += len(words)
            g += sum(holders(q.field, w, False) for w, _ in words)
        elif isinstance(q, Near):
            u += len(q.words)
            for w in q.words:
                g += holders(q.field, w[:-1], True) if w.endswith("*") else holders(q.field, w, False)
    return t, u, g


def facet_shape(
    matching: list[Doc], requests: Mapping[str, Request], selections: Mapping[str, Selection]
) -> tuple[int, int, int, int]:
    """n, q, w and y."""
    w = y = 0
    for request in requests.values():
        tree = isinstance(request, Tree)
        own = 0
        for doc in matching:
            values = doc.get(request.field, [])
            own += sum(v.count("/") + 1 for v in values) if tree else len(values)
            if request.distinct is not None:
                groups = len(doc.get(request.distinct, []))
                own += len(values) * groups + groups
        if isinstance(request, Ranges):
            own += len(request.spans)
            y += own
        w += own
    for name, selection in selections.items():
        below = isinstance(selection, Below)
        own = 0
        for doc in matching:
            values = doc.get(name, [])
            own += sum(v.count("/") + 1 for v in values) if below else len(values)
        if isinstance(selection, AnyOf):
            own += len(selection.values)
        elif isinstance(selection, Below):
            own += len(selection.nodes)
        else:
            own += len(selection.spans)
            y += own
        w += own
    return len(matching), len(requests) + len(selections), w, y
