"""The most literal implementation of sections 1-7 of the contract: enumerate everything.

It uses only the data types of ``quern.api``. Speed is not a goal; being obviously right is.
"""

from __future__ import annotations

import copy
import html
import math
from collections.abc import Callable, Iterator, Mapping, Sequence
from typing import Any

from quern.api import (
    AnyOf,
    Below,
    Bool,
    Bucket,
    DocumentError,
    Facet,
    Fragment,
    Hit,
    Keyword,
    Near,
    Number,
    Phrase,
    Prefix,
    Query,
    QueryError,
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
    Within,
)

Token = tuple[int, int, int, str, int]  # value index, start, end, word, position
Doc = dict[str, list[Any]]
Core = tuple[int, int, int]  # value index, start, end
Candidate = tuple[int, int, Core, int]  # first flat token, one past the last, core, score
Chooser = Callable[[list[Candidate], int, int], list[Candidate]]


# -- text ---------------------------------------------------------------------


def words_of(value: str) -> list[tuple[int, int, str]]:
    result = []
    i = 0
    while i < len(value):
        if not value[i].isalnum():
            i += 1
            continue
        j = i
        while j < len(value) and value[j].isalnum():
            j += 1
        result.append((i, j, value[i:j].lower()))
        i = j
    return result


def tokens_of(values: Sequence[str], gap: int) -> list[Token]:
    result: list[Token] = []
    for index, value in enumerate(values):
        for number, (start, end, word) in enumerate(words_of(value)):
            if not result:
                position = 0
            elif number == 0:
                position = result[-1][4] + 1 + gap
            else:
                position = result[-1][4] + 1
            result.append((index, start, end, word, position))
    return result


def terms_of(schema: Schema, tokens: list[Token]) -> dict[int, set[str]]:
    result = {}
    for token in tokens:
        word, position = token[3], token[4]
        if word not in schema.stopwords:
            result[position] = {word, *schema.synonyms.get(word, ())}
    return result


def phrase_words(schema: Schema, text: str) -> list[tuple[str, int]]:
    return [(word, q) for q, (_, _, word) in enumerate(words_of(text)) if word not in schema.stopwords]


def occurrences(terms: dict[int, set[str]], words: list[tuple[str, int]]) -> list[int]:
    if not words:
        return []
    candidates = {position - q for position in terms for _, q in words}
    return sorted(s for s in candidates if all(word in terms.get(s + q, set()) for word, q in words))


def stands_for(word: str, term: str) -> bool:
    if word.endswith("*"):
        return term.startswith(word[:-1])
    return term == word


def witness_exists(options: list[list[int]], distance: int, chosen: tuple[int, ...]) -> bool:
    """Plain backtracking: extend ``chosen`` by one position for every list in ``options``."""
    if not options:
        return True
    for position in options[0]:
        if position in chosen:
            continue
        extended = (*chosen, position)
        if max(extended) - min(extended) > distance:
            continue
        if witness_exists(options[1:], distance, extended):
            return True
    return False


def near_positions(terms: dict[int, set[str]], words: tuple[str, ...], distance: int) -> set[int]:
    """The union of all witnesses: try every word at every position it can take."""
    options = [sorted(p for p in terms if any(stands_for(w, t) for t in terms[p])) for w in words]
    result: set[int] = set()
    for i, positions in enumerate(options):
        rest = options[:i] + options[i + 1 :]
        for position in positions:
            if position not in result and witness_exists(rest, distance, (position,)):
                result.add(position)
    return result


def has_witness(terms: dict[int, set[str]], words: tuple[str, ...], distance: int) -> bool:
    options = [sorted(p for p in terms if any(stands_for(w, t) for t in terms[p])) for w in words]
    return witness_exists(options, distance, ())


# -- validation ---------------------------------------------------------------


def check_query(schema: Schema, query: Query) -> None:
    if isinstance(query, Bool):
        for sub in (*query.must, *query.should, *query.must_not, *query.filter):
            check_query(schema, sub)
        return
    kind = schema.fields.get(query.field)
    if isinstance(query, Term | Prefix):
        good = isinstance(kind, Text | Keyword)
    elif isinstance(query, Phrase | Near):
        good = isinstance(kind, Text)
    else:
        good = isinstance(kind, Number)
    if not good:
        raise QueryError("field")
    if isinstance(query, Near) and (not 1 <= len(query.words) <= 8 or query.distance < 0):
        raise QueryError("near")


def check_field(schema: Schema, name: str, kind: type) -> None:
    if not isinstance(schema.fields.get(name), kind):
        raise QueryError("field")


def check_facets(
    schema: Schema, requests: Mapping[str, Request], selections: Mapping[str, Selection]
) -> None:
    for request in requests.values():
        check_field(schema, request.field, Number if isinstance(request, Ranges) else Keyword)
        if request.distinct is not None:
            check_field(schema, request.distinct, Keyword)
        if not isinstance(request, Ranges) and (request.limit < 1 or request.min_count < 1):
            raise QueryError("limit")
    for name, selection in selections.items():
        check_field(schema, name, Number if isinstance(selection, Within) else Keyword)


# -- paths and facets ---------------------------------------------------------


def nodes_of(value: str) -> list[str]:
    parts = value.split("/")
    return ["/".join(parts[: i + 1]) for i in range(len(parts))]


def in_span(number: int, span: Span) -> bool:
    return (span.low is None or span.low <= number) and (span.high is None or number < span.high)


def fits(selection: Selection, value: Any) -> bool:
    if isinstance(selection, AnyOf):
        return value in selection.values
    if isinstance(selection, Below):
        return any(node in selection.nodes for node in nodes_of(value))
    return any(in_span(value, span) for span in selection.spans)


def passes(doc: Doc, name: str, selection: Selection) -> bool:
    return any(fits(selection, value) for value in doc.get(name, []))


def relevant(request: Request, value: Any) -> bool:
    if not isinstance(request, Tree) or request.under == "":
        return True
    under = request.under
    return under in nodes_of(value) and len(value.split("/")) > len(under.split("/"))


def buckets_of(request: Request, value: Any) -> set[Any]:
    """The buckets a relevant value falls into; for Ranges a bucket is the index of its span."""
    if isinstance(request, Values):
        return {value}
    if isinstance(request, Tree):
        depth = len(request.under.split("/")) if request.under != "" else 0
        return {nodes_of(value)[depth]}
    return {i for i, span in enumerate(request.spans) if in_span(value, span)}


def facet_of(request: Request, docs: list[Doc]) -> Facet:
    def measure(subset: list[Doc]) -> int:
        if request.distinct is None:
            return len(subset)
        return len({value for doc in subset for value in doc.get(request.distinct, [])})

    def values(doc: Doc) -> list[Any]:
        return [value for value in doc.get(request.field, []) if relevant(request, value)]

    def count(bucket: Any) -> int:
        return measure([d for d in docs if any(bucket in buckets_of(request, v) for v in values(d))])

    returned: list[Any]
    if isinstance(request, Ranges):
        returned = list(range(len(request.spans)))
        buckets = tuple(Bucket(span, count(i)) for i, span in enumerate(request.spans))
    else:
        labels = {label for doc in docs for v in values(doc) for label in buckets_of(request, v)}
        counted = [(label, count(label)) for label in labels]
        kept = sorted(
            ((label, n) for label, n in counted if n >= request.min_count), key=lambda x: (-x[1], x[0])
        )[: request.limit]
        returned = [label for label, _ in kept]
        buckets = tuple(Bucket(label, n) for label, n in kept)
    chosen = set(returned)
    others = [d for d in docs if any(not (buckets_of(request, v) & chosen) for v in values(d))]
    missing = [d for d in docs if not values(d)]
    return Facet(measure(docs), buckets, measure(others), measure(missing))


# -- choosing cores -----------------------------------------------------------


def rank(choice: Sequence[Candidate]) -> tuple[int, int, int, list[Core]]:
    cores = [c[2] for c in choice]
    return (-sum(c[3] for c in choice), len(cores), sum(e - s for _, s, e in cores), cores)


def choose_exhaustive(candidates: list[Candidate], count: int, tokens: int) -> list[Candidate]:
    """Every set of at most ``count`` disjoint runs; the smallest rank wins."""
    ordered = sorted(candidates, key=lambda c: (c[0], c[1]))

    def choices(free: int, left: int) -> Iterator[list[Candidate]]:
        yield []
        if left == 0:
            return
        for candidate in ordered:
            if candidate[0] >= free:
                for rest in choices(candidate[1], left - 1):
                    yield [candidate, *rest]

    return min(choices(0, count), key=rank)


Cell = tuple[int, int, int, list[Core], list[Candidate]]  # -score, cores, length, list, choice


def choose_dp(candidates: list[Candidate], count: int, tokens: int) -> list[Candidate]:
    """best[i] with k cores: the best choice among the tokens from i on; the whole list is kept."""
    starting: list[list[Candidate]] = [[] for _ in range(tokens)]
    for candidate in candidates:
        starting[candidate[0]].append(candidate)
    empty: Cell = (0, 0, 0, [], [])
    previous = [empty] * (tokens + 1)
    for _ in range(min(count, tokens)):
        current = [empty] * (tokens + 1)
        for i in range(tokens - 1, -1, -1):
            best = current[i + 1]
            for candidate in starting[i]:
                _, after, core, score = candidate
                rest = previous[after]
                option: Cell = (
                    rest[0] - score,
                    rest[1] + 1,
                    rest[2] + core[2] - core[1],
                    [core, *rest[3]],
                    [candidate, *rest[4]],
                )
                if option[:4] < best[:4]:
                    best = option
            current[i] = best
        previous = current
    return previous[0][4]


# -- the model ----------------------------------------------------------------


class Model:
    def __init__(self, schema: Schema, chooser: Chooser = choose_dp) -> None:
        self.schema = schema
        self.chooser = chooser
        self.docs: list[tuple[str, Doc]] = []  # the state

    # -- documents

    def add(self, key: str, fields: Mapping[str, Any]) -> None:
        doc: Doc = {}
        for name, given in fields.items():
            kind = self.schema.fields.get(name)
            if kind is None:
                raise DocumentError(name)
            wanted = int if isinstance(kind, Number) else str
            if isinstance(given, str | int):
                values = [given]
            elif isinstance(given, Sequence):
                values = list(given)
            else:
                raise DocumentError(name)
            if not all(isinstance(v, wanted) and not isinstance(v, bool) for v in values):
                raise DocumentError(name)
            if values:
                doc[name] = values
        self.delete(key)
        self.docs.append((key, doc))

    def delete(self, key: str) -> bool:
        kept = [(k, d) for k, d in self.docs if k != key]
        existed = len(kept) < len(self.docs)
        self.docs = kept
        return existed

    def get(self, key: str) -> Doc | None:
        for k, doc in self.docs:
            if k == key:
                return copy.deepcopy(doc)
        return None

    def searcher(self) -> Model:
        picture = Model(self.schema, self.chooser)
        picture.docs = copy.deepcopy(self.docs)
        return picture

    # -- matching and scoring

    def _tokens(self, doc: Doc, name: str) -> list[Token]:
        kind = self.schema.fields[name]
        assert isinstance(kind, Text)
        return tokens_of(doc.get(name, []), kind.gap)

    def _terms(self, doc: Doc, name: str) -> list[set[str]]:
        """The terms of each position (Text) or value (Keyword)."""
        if isinstance(self.schema.fields[name], Keyword):
            return [{value} for value in doc.get(name, [])]
        return list(terms_of(self.schema, self._tokens(doc, name)).values())

    def matches(self, query: Query, doc: Doc) -> bool:
        if isinstance(query, Term):
            return any(query.text in terms for terms in self._terms(doc, query.field))
        if isinstance(query, Prefix):
            return any(t.startswith(query.text) for terms in self._terms(doc, query.field) for t in terms)
        if isinstance(query, Phrase):
            terms = terms_of(self.schema, self._tokens(doc, query.field))
            return bool(occurrences(terms, phrase_words(self.schema, query.text)))
        if isinstance(query, Near):
            terms = terms_of(self.schema, self._tokens(doc, query.field))
            return has_witness(terms, query.words, query.distance)
        if isinstance(query, Range):
            return any(
                (query.low is None or query.low <= x) and (query.high is None or x <= query.high)
                for x in doc.get(query.field, [])
            )
        if not all(self.matches(q, doc) for q in (*query.must, *query.filter)):
            return False
        if any(self.matches(q, doc) for q in query.must_not):
            return False
        if not query.must and not query.filter and query.should:
            return any(self.matches(q, doc) for q in query.should)
        return True

    def _length(self, doc: Doc, name: str) -> int:
        if isinstance(self.schema.fields[name], Keyword):
            return len(doc.get(name, []))
        return len(self._tokens(doc, name))

    def _idf(self, name: str, term: str) -> float:
        n = sum(1 for _, d in self.docs if self._length(d, name) > 0)
        df = sum(1 for _, d in self.docs if any(term in terms for terms in self._terms(d, name)))
        return math.log(1 + (n - df + 0.5) / (df + 0.5))

    def _norm(self, doc: Doc, name: str, f: int) -> float:
        lengths = [self._length(d, name) for _, d in self.docs]
        positive = [x for x in lengths if x > 0]
        average = sum(positive) / len(positive)
        return 2.2 * f / (f + 1.2 * (0.25 + 0.75 * self._length(doc, name) / average))

    def weight(self, query: Query, doc: Doc) -> float:
        """The weight of a query that matches the document."""
        if isinstance(query, Bool):
            return sum(
                (self.weight(q, doc) for q in (*query.must, *query.should) if self.matches(q, doc)), 0.0
            )
        if isinstance(query, Range):
            return 0.0
        if isinstance(query, Prefix | Near):
            return float(query.boost)
        if isinstance(query, Term):
            f = sum(1 for terms in self._terms(doc, query.field) if query.text in terms)
            return query.boost * self._idf(query.field, query.text) * self._norm(doc, query.field, f)
        words = phrase_words(self.schema, query.text)
        f = len(occurrences(terms_of(self.schema, self._tokens(doc, query.field)), words))
        idf = sum(self._idf(query.field, word) for word, _ in words)
        return query.boost * idf * self._norm(doc, query.field, f)

    def _matching(self, query: Query) -> list[tuple[str, Doc]]:
        check_query(self.schema, query)
        return [(k, d) for k, d in self.docs if self.matches(query, d)]

    def count(self, query: Query) -> int:
        return len(self._matching(query))

    def search(self, query: Query, limit: int = 10) -> list[Hit]:
        if limit < 1:
            raise QueryError("limit")
        hits = [Hit(k, round(self.weight(query, d), 6)) for k, d in self._matching(query)]
        return sorted(hits, key=lambda h: -h.score)[:limit]

    # -- facets

    def facets(
        self,
        query: Query,
        requests: Mapping[str, Request],
        selections: Mapping[str, Selection] = {},
    ) -> dict[str, Facet]:
        check_query(self.schema, query)
        check_facets(self.schema, requests, selections)
        matching = [d for _, d in self._matching(query)]
        result = {}
        for name, request in requests.items():
            docs = [
                d
                for d in matching
                if all(passes(d, f, s) for f, s in selections.items() if f != request.field)
            ]
            result[name] = facet_of(request, docs)
        return result

    # -- highlights

    def _active(self, query: Query, doc: Doc) -> Iterator[Query]:
        yield query
        if isinstance(query, Bool):
            for sub in (*query.must, *query.should):
                if self.matches(sub, doc):
                    yield from self._active(sub, doc)

    def clauses(self, query: Query, doc: Doc, name: str) -> list[Query]:
        result: list[Query] = []
        for q in self._active(query, doc):
            if isinstance(q, Term | Prefix | Phrase | Near) and q.field == name and q not in result:
                result.append(q)
        return result

    def marks(self, clause: Query, tokens: list[Token]) -> set[int]:
        """The indices of the tokens of the field that the clause marks."""
        terms = terms_of(self.schema, tokens)
        positions: set[int] = set()
        if isinstance(clause, Term):
            positions = {p for p, ts in terms.items() if clause.text in ts}
        elif isinstance(clause, Prefix):
            positions = {p for p, ts in terms.items() if any(t.startswith(clause.text) for t in ts)}
        elif isinstance(clause, Phrase):
            words = phrase_words(self.schema, clause.text)
            positions = {s + q for s in occurrences(terms, words) for _, q in words}
        elif isinstance(clause, Near):
            positions = near_positions(terms, clause.words, clause.distance)
        return {i for i, token in enumerate(tokens) if token[4] in positions}

    def highlight(
        self, query: Query, key: str, field: str, size: int = 160, count: int = 3
    ) -> list[Fragment]:
        check_query(self.schema, query)
        check_field(self.schema, field, Text)
        if size < 1 or count < 1:
            raise QueryError("size or count")
        doc = self.get(key)
        if doc is None or not self.matches(query, doc):
            return []
        tokens = self._tokens(doc, field)
        clauses = [(c, self.marks(c, tokens)) for c in self.clauses(query, doc, field)]
        candidates: list[Candidate] = []
        for a, first in enumerate(tokens):
            for b in range(a, len(tokens)):
                last = tokens[b]
                if last[0] != first[0] or last[2] - first[1] > size:
                    break
                run = set(range(a, b + 1))
                score = sum(c.boost for c, marked in clauses if marked & run)  # type: ignore[union-attr]
                candidates.append((a, b + 1, (first[0], first[1], last[2]), score))
        chosen = sorted(self.chooser(candidates, count, len(tokens)), key=lambda c: c[2])
        marked = {i for _, m in clauses for i in m}
        spans = [(tokens[i][0], tokens[i][1], tokens[i][2]) for i in sorted(marked)]
        return fragments(tokens, spans, [(c[2], c[3]) for c in chosen], size)


def fragments(
    tokens: list[Token], marked: list[Core], cores: list[tuple[Core, int]], size: int
) -> list[Fragment]:
    result: list[Fragment] = []
    for number, ((value, core_start, core_end), score) in enumerate(cores):
        here = [t for t in tokens if t[0] == value]
        r = size - (core_end - core_start)
        floor = core_start - r // 2
        before = [f.end for f in result if f.value == value]
        start = min(t[1] for t in here if t[1] >= floor and all(t[1] > end for end in before))
        limits = [c[1] for c, _ in cores[number + 1 :] if c[0] == value]
        end = max(t[2] for t in here if t[2] <= start + size and all(t[2] < s for s in limits))
        marks = tuple((s, e) for v, s, e in marked if v == value and s >= start and e <= end)
        result.append(Fragment(value, start, end, marks, score))
    return result


def render(value: str, fragment: Fragment, before: str = "<em>", after: str = "</em>") -> str:
    pieces = []
    at = fragment.start
    for start, end in fragment.marks:
        pieces.append(html.escape(value[at:start]))
        pieces.append(before + html.escape(value[start:end]) + after)
        at = end
    pieces.append(html.escape(value[at : fragment.end]))
    return "".join(pieces)


__all__ = ["Model", "choose_dp", "choose_exhaustive", "fragments", "render"]
