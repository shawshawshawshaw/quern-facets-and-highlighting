"""Directed cases for tests 1-11. Expected values are written by hand and also checked on the model."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from harness import PLAIN, Case, Docs, Op, Pair, Problem, adds, directed
from quern.api import (
    AnyOf,
    Below,
    Bool,
    Bucket,
    Config,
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

ALL = Bool()


def facet(total: int, buckets: Sequence[tuple[Any, int]], others: int = 0, missing: int = 0) -> Facet:
    return Facet(total, tuple(Bucket(label, n) for label, n in buckets), others, missing)


def one(
    name: str,
    basis: tuple[int, str],
    schema: Schema,
    docs: Docs,
    request: Request,
    expected: Facet,
    query: Query = ALL,
    selections: dict[str, Selection] | None = None,
) -> Case:
    return many(name, basis, schema, docs, {"r": request}, {"r": expected}, query, selections)


def many(
    name: str,
    basis: tuple[int, str],
    schema: Schema,
    docs: Docs,
    requests: dict[str, Request],
    expected: dict[str, Facet],
    query: Query = ALL,
    selections: dict[str, Selection] | None = None,
) -> Case:
    chosen = selections or {}
    return directed(name, basis, schema, docs, lambda s, _: s.facets(query, requests, chosen), expected)


# -- 1: values ----------------------------------------------------------------

BASIC = Schema({"b": Keyword(), "tags": Keyword(), "t": Text(), "n": Number()})
ITEMS: Docs = [
    ("1", {"b": "acme", "tags": ["red", "red", "blue"]}),
    ("2", {"b": "bolt", "tags": ["red"]}),
    ("3", {"b": ["acme", "acme"], "tags": ["green", "blue"]}),
    ("4", {"tags": []}),
    ("5", {"b": "Zeta", "tags": "red"}),
    ("6", {"b": ""}),
]
COUNT = (6, "The **count** of a bucket is M of the documents of the request with at least one value")
ORDER = (6, "equal counts by ascending label (in the order of\n`str`), and of these the first `limit`")
OTHERS = (6, "those with at least one relevant value that falls into none of the returned buckets")
MISSING = (
    6,
    "`total` is M of all documents of the request, `missing` is M of those without a relevant value",
)
LEAST = (6, "return the buckets whose count is at least `min_count`")


def test_01() -> list[Case]:
    tags = [("red", 3), ("blue", 2), ("green", 1)]
    brands = [("acme", 2), ("", 1), ("Zeta", 1), ("bolt", 1)]
    letters: Docs = [("a", {"b": "é"}), ("b", {"b": "z"}), ("c", {"b": "E"}), ("d", {"b": "a/b"})]
    return [
        one(
            "repeated values count a document once", COUNT, BASIC, ITEMS, Values("tags"), facet(6, tags, 0, 2)
        ),
        one("ties are in str order", ORDER, BASIC, ITEMS, Values("b"), facet(6, brands, 0, 1)),
        one("limit and others", OTHERS, BASIC, ITEMS, Values("b", limit=2), facet(6, brands[:2], 2, 1)),
        one("min_count", LEAST, BASIC, ITEMS, Values("b", min_count=2), facet(6, brands[:1], 3, 1)),
        one("no bucket is large enough", LEAST, BASIC, ITEMS, Values("b", min_count=3), facet(6, [], 5, 1)),
        one(
            "others counts a document that is also in a returned bucket",
            OTHERS,
            BASIC,
            ITEMS,
            Values("tags", limit=1),
            facet(6, tags[:1], 2, 2),
        ),
        one(
            "no matching document",
            MISSING,
            BASIC,
            ITEMS,
            Values("tags"),
            facet(0, []),
            query=Term("b", "nobody"),
        ),
        one(
            "min_count applies before limit",
            LEAST,
            BASIC,
            ITEMS,
            Values("tags", limit=2, min_count=2),
            facet(6, tags[:2], 1, 2),
        ),
        one(
            "labels are whole values in code point order",
            ORDER,
            BASIC,
            letters,
            Values("b"),
            facet(4, [("E", 1), ("a/b", 1), ("z", 1), ("é", 1)]),
        ),
        many(
            "two requests on one field",
            (6, "`requests` maps names of the caller's choice to requests"),
            BASIC,
            ITEMS,
            {"few": Values("tags", limit=1), "all": Values("tags")},
            {"few": facet(6, tags[:1], 2, 2), "all": facet(6, tags, 0, 2)},
        ),
        one(
            "the query restricts the documents",
            (6, "**The documents of a request** are those that match the query"),
            BASIC,
            ITEMS,
            Values("tags"),
            facet(3, [("red", 3), ("blue", 1)]),
            query=Term("tags", "red"),
        ),
        many(
            "no requests give an empty result",
            (6, "has one `Facet` under each of these names"),
            BASIC,
            ITEMS,
            {},
            {},
        ),
    ]


# -- 2: trees -----------------------------------------------------------------

PATHS = Schema({"p": Keyword()})
TREE: Docs = [
    ("1", {"p": ["a/b/c", "a/b/d"]}),
    ("2", {"p": "a/b"}),
    ("3", {"p": "a"}),
    ("4", {"p": "ab/c"}),
    ("5", {"p": "x/y"}),
    ("6", {}),
    ("7", {"p": ""}),
    ("8", {"p": "a//z"}),
    ("9", {"p": "/lead"}),
    ("10", {"p": "a/"}),
]
TREE_BUCKET = (6, "the bucket labelled with the node of the value that is one level deeper than `under`")
DEEPER = (6, "the values that have `under` as one of their nodes and are deeper than it")
PARTS = (6, 'The parts of a string are `value.split("/")`')


def test_02() -> list[Case]:
    def tree(name: str, basis: tuple[int, str], request: Tree, expected: Facet, docs: Docs = TREE) -> Case:
        return one(name, basis, PATHS, docs, request, expected)

    top = [("a", 5), ("", 2), ("ab", 1), ("x", 1)]
    deep: Docs = [("1", {"p": "a/b/c/d/e"}), ("2", {"p": "a/b/c/d"}), ("3", {"p": "a/b/c/x/e"})]
    twice: Docs = [("1", {"p": ["q/1", "q/2", "q"]}), ("2", {"p": ["r", "r/1"]})]
    return [
        tree("top level", TREE_BUCKET, Tree("p"), facet(10, top, 0, 1)),
        tree("under a node", DEEPER, Tree("p", under="a"), facet(10, [("a/", 2), ("a/b", 2)], 0, 6)),
        tree("second level", DEEPER, Tree("p", under="a/b"), facet(10, [("a/b/c", 1), ("a/b/d", 1)], 0, 9)),
        tree("under ends in an empty part", PARTS, Tree("p", under="a/"), facet(10, [("a//z", 1)], 0, 9)),
        tree("a string prefix is not a node", DEEPER, Tree("p", under="ab"), facet(10, [("ab/c", 1)], 0, 9)),
        tree("a value equal to under is not deeper", DEEPER, Tree("p", under="a/b/c"), facet(10, [], 0, 10)),
        tree("a part in the middle is not a node", DEEPER, Tree("p", under="b"), facet(10, [], 0, 10)),
        tree("limit at the top", OTHERS, Tree("p", limit=1), facet(10, top[:1], 4, 1)),
        tree(
            "limit breaks a tie by label",
            ORDER,
            Tree("p", under="a", limit=1),
            facet(10, [("a/", 2)], 2, 6),
        ),
        tree("min_count", LEAST, Tree("p", min_count=2), facet(10, top[:2], 2, 1)),
        tree("values under one node count once", COUNT, Tree("p"), facet(2, [("q", 1), ("r", 1)]), twice),
        tree(
            "value and child of one node",
            DEEPER,
            Tree("p", under="r"),
            facet(2, [("r/1", 1)], 0, 1),
            twice,
        ),
        tree(
            "deep under",
            TREE_BUCKET,
            Tree("p", under="a/b/c/d"),
            facet(3, [("a/b/c/d/e", 1)], 0, 2),
            deep,
        ),
        tree(
            "branch in the middle of a path",
            TREE_BUCKET,
            Tree("p", under="a/b/c"),
            facet(3, [("a/b/c/d", 2), ("a/b/c/x", 1)]),
            deep,
        ),
    ]


# -- 3: ranges ----------------------------------------------------------------

NUM = Schema({"n": Number()})
NUMBERS: Docs = [
    ("1", {"n": [1, 2, 3]}),
    ("2", {"n": 5}),
    ("3", {"n": 10}),
    ("4", {}),
    ("5", {"n": [-5, 100]}),
    ("6", {"n": [10, 10]}),
]
HALF = (6, "A number x lies in a `Span` if low ≤ x < high; None means no limit.")
PER_SPAN = (
    6,
    "There is one bucket per span, labelled with it, in the order of the request; equal spans have",
)
ALL_SPANS = (6, "`Ranges` returns all its buckets.")


def test_03() -> list[Case]:
    def ranges(
        name: str,
        basis: tuple[int, str],
        spans: list[Span],
        counts: list[int],
        others: int,
        total: int = 6,
        missing: int = 1,
        docs: Docs = NUMBERS,
        query: Query = ALL,
    ) -> Case:
        expected = facet(total, list(zip(spans, counts, strict=True)), others, missing)
        return one(name, basis, NUM, docs, Ranges("n", tuple(spans)), expected, query=query)

    big = 2**63 - 1
    edge: Docs = [("1", {"n": big}), ("2", {"n": -(2**63)}), ("3", {"n": 0})]
    return [
        ranges("half open", HALF, [Span(1, 5), Span(5, 10), Span(10, None)], [1, 1, 3], 1),
        ranges("open low end", HALF, [Span(None, 1)], [1], 5),
        ranges("open at both ends", HALF, [Span()], [5], 0),
        ranges("overlapping", ALL_SPANS, [Span(0, 10), Span(2, 6)], [2, 2], 3),
        ranges("equal spans", PER_SPAN, [Span(1, 5), Span(1, 5)], [1, 1], 4),
        ranges("empty spans", ALL_SPANS, [Span(5, 5), Span(7, 3)], [0, 0], 5),
        ranges("no spans", OTHERS, [], [], 5),
        ranges("request order is kept", PER_SPAN, [Span(100, 101), Span(0, 0), Span(1, 2)], [1, 0, 1], 5),
        ranges("others and a bucket at once", OTHERS, [Span(1, 2)], [1], 5),
        ranges("widest span", HALF, [Span(-(2**63), big)], [2], 1, 3, 0, edge),
        ranges(
            "a range query includes both ends",
            (4, "matches if the document has a number in the field with low ≤ number ≤ high"),
            [Span(5, 10)],
            [1],
            2,
            total=3,
            missing=0,
            query=Range("n", 5, 10),
        ),
        ranges(
            "gap between spans",
            OTHERS,
            [Span(None, 3), Span(4, 6), Span(11, None)],
            [2, 1, 1],
            3,
        ),
    ]


# -- 4: distinct --------------------------------------------------------------

GROUPS = Schema({"g": Keyword(), "b": Keyword(), "p": Keyword(), "n": Number()})
OFFERS: Docs = [
    ("a", {"b": "x", "g": ["u1", "u2"], "p": "s/t", "n": 1}),
    ("b", {"b": "x", "g": "u1", "p": "s/u", "n": 2}),
    ("c", {"b": "y", "g": "u1", "p": "s/t", "n": [3, 20]}),
    ("d", {"b": "y", "p": "v", "n": 4}),
    ("e", {"b": "z"}),
    ("f", {"g": "u3"}),
    ("h", {"b": "w", "g": ["u3", "u3"]}),
]
MEASURE = (6, "if the request has `distinct=g`, the number of different\nvalues that the documents in D have")
ADDS = (6, "A document without a value in g adds nothing; one with several adds them all.")


def test_04() -> list[Case]:
    def case(name: str, basis: tuple[int, str], request: Request, expected: Facet, q: Query = ALL) -> Case:
        return one(name, basis, GROUPS, OFFERS, request, expected, query=q)

    spans = (Span(0, 3), Span(3, 10), Span(10, None), Span(50, 60))
    brands = [("x", 2), ("w", 1), ("y", 1)]
    return [
        case("values", MEASURE, Values("b", distinct="g"), facet(3, brands, 0, 1)),
        case("others is a union", OTHERS, Values("b", distinct="g", limit=1), facet(3, brands[:1], 2, 1)),
        case(
            "min_count uses the measure",
            LEAST,
            Values("b", distinct="g", min_count=2),
            facet(3, brands[:1], 2, 1),
        ),
        case(
            "limit orders by the measure",
            ORDER,
            Values("b", distinct="g", limit=2),
            facet(3, brands[:2], 1, 1),
        ),
        case("tree", MEASURE, Tree("p", distinct="g"), facet(3, [("s", 2)], 0, 1)),
        case(
            "tree under", ADDS, Tree("p", under="s", distinct="g"), facet(3, [("s/t", 2), ("s/u", 1)], 0, 1)
        ),
        case(
            "ranges keep buckets that measure zero",
            ALL_SPANS,
            Ranges("n", spans, distinct="g"),
            facet(3, list(zip(spans, [2, 1, 1, 0], strict=True)), 0, 1),
        ),
        case(
            "distinct on the field itself",
            MEASURE,
            Values("b", distinct="b"),
            facet(4, [("w", 1), ("x", 1), ("y", 1), ("z", 1)]),
        ),
        case(
            "distinct on the field itself with several values",
            ADDS,
            Values("g", distinct="g"),
            facet(3, [("u1", 2), ("u2", 2), ("u3", 1)]),
        ),
        case(
            "documents without any distinct value",
            ADDS,
            Values("b", distinct="g"),
            facet(0, []),
            q=Term("b", "z"),
        ),
        case(
            "zero buckets are dropped and others is empty",
            LEAST,
            Values("b", distinct="g"),
            facet(0, []),
            q=Term("p", "v"),
        ),
        many(
            "different measures in one call",
            MEASURE,
            GROUPS,
            OFFERS,
            {"docs": Values("b", limit=2), "groups": Values("b", distinct="g", limit=2)},
            {"docs": facet(7, [("x", 2), ("y", 2)], 2, 1), "groups": facet(3, brands[:2], 1, 1)},
        ),
    ]


# -- 5: selections ------------------------------------------------------------

SHOP = Schema({"brand": Keyword(), "color": Keyword(), "cat": Keyword(), "price": Number(), "t": Text()})
GOODS: Docs = [
    ("1", {"brand": "acme", "color": "red", "cat": "tool/saw", "price": 10}),
    ("2", {"brand": "acme", "color": "blue", "cat": "tool/drill", "price": 20}),
    ("3", {"brand": "bolt", "color": "red", "cat": "toy", "price": 30}),
    ("4", {"brand": "bolt", "color": "blue", "cat": "tool/saw/hand", "price": [5, 50]}),
    ("5", {"brand": "core", "color": "red"}),
]
OWN = (6, "A selection\nnever restricts the requests for its own field")
PASS = (6, "A document *passes* a selection on a field if at least one of its values in that field fits")
BELOW = (6, "`Below` (`Keyword`): one of the nodes of the value is one of `nodes`")
BOTH = [("acme", 2), ("bolt", 2), ("core", 1)]


def test_05() -> list[Case]:
    def keys(name: str, basis: tuple[int, str], selections: dict[str, Selection], brands: list[str]) -> Case:
        """Which documents pass selections on other fields, seen through a request on ``brand``."""
        chosen = [d["brand"] for k, d in GOODS if k in brands]
        counts = sorted({(b, chosen.count(b)) for b in chosen}, key=lambda x: (-x[1], x[0]))
        expected = facet(len(brands), counts)
        return one(name, basis, SHOP, GOODS, Values("brand"), expected, selections=selections)

    spans = (Span(None, 15), Span(15, None))
    return [
        many(
            "own field is not restricted",
            OWN,
            SHOP,
            GOODS,
            {"brand": Values("brand"), "color": Values("color")},
            {"brand": facet(5, BOTH), "color": facet(2, [("blue", 1), ("red", 1)])},
            selections={"brand": AnyOf(("acme",))},
        ),
        many(
            "each request drops only its own selection",
            OWN,
            SHOP,
            GOODS,
            {"brand": Values("brand"), "color": Values("color"), "price": Ranges("price", spans)},
            {
                "brand": facet(3, [("acme", 1), ("bolt", 1), ("core", 1)]),
                "color": facet(2, [("blue", 1), ("red", 1)]),
                "price": facet(1, [(spans[0], 1), (spans[1], 0)]),
            },
            selections={"brand": AnyOf(("acme",)), "color": AnyOf(("red",))},
        ),
        keys("below a node", BELOW, {"cat": Below(("tool/saw",))}, ["1", "4"]),
        keys("below is by nodes, not prefixes", BELOW, {"cat": Below(("too", "saw", "tool/sa"))}, []),
        keys("any of several nodes", BELOW, {"cat": Below(("toy", "tool/saw/hand"))}, ["3", "4"]),
        keys("within is half open", HALF, {"price": Within((Span(10, 20),))}, ["1"]),
        keys("within several spans", PASS, {"price": Within((Span(None, 10), Span(50, None)))}, ["4"]),
        keys("empty tuple of values", PASS, {"color": AnyOf(())}, []),
        keys("empty tuple of nodes", PASS, {"cat": Below(())}, []),
        keys("empty tuple of spans", PASS, {"price": Within(())}, []),
        keys(
            "a document without the field does not pass",
            PASS,
            {"cat": Below(("tool", "toy"))},
            ["1", "2", "3", "4"],
        ),
        keys(
            "selections are combined",
            (6, "pass the selections on all fields *other than the field of the request*"),
            {"cat": Below(("tool",)), "color": AnyOf(("blue",)), "price": Within((Span(None, 25),))},
            ["2", "4"],
        ),
        many(
            "two requests on the selected field",
            OWN,
            SHOP,
            GOODS,
            {"tree": Tree("cat"), "values": Values("cat", limit=1), "brand": Values("brand")},
            {
                "tree": facet(5, [("tool", 3), ("toy", 1)], 0, 1),
                "values": facet(5, [("tool/drill", 1)], 3, 1),
                "brand": facet(1, [("bolt", 1)]),
            },
            selections={"cat": Below(("toy",))},
        ),
        one(
            "a selection on the distinct field restricts",
            OWN,
            SHOP,
            GOODS,
            Values("brand", distinct="color"),
            facet(1, [("acme", 1), ("bolt", 1), ("core", 1)]),
            selections={"color": AnyOf(("red",))},
        ),
        many(
            "a ranges request ignores its own selection",
            OWN,
            SHOP,
            GOODS,
            {"price": Ranges("price", spans)},
            {"price": facet(5, [(spans[0], 2), (spans[1], 3)], 0, 1)},
            selections={"price": Within((Span(1000, None),))},
        ),
        many(
            "the query still restricts the selected field",
            (6, "**The documents of a request** are those that match the query"),
            SHOP,
            GOODS,
            {"color": Values("color")},
            {"color": facet(3, [("red", 3)])},
            query=Term("color", "red"),
            selections={"color": AnyOf(("blue",))},
        ),
    ]


# -- 6: facets and the index --------------------------------------------------

LIVE = Schema(
    {"c": Keyword(), "n": Number(), "t": Text(gap=1)},
    stopwords=frozenset({"the"}),
    synonyms={"big": ("large", "huge thing")},
)
PARITY = ["even", "odd"]


def item(i: int) -> tuple[str, dict[str, Any]]:
    words = ["the big dog", "a large cat", "Big BIG bird", "the the"]
    return f"k{i}", {"c": PARITY[i % 2], "n": i, "t": [words[i % 4], "dog days"]}


ITEMS12: Docs = [item(i) for i in range(12)]
SPLIT = (Span(None, 5), Span(5, None))
REQUESTS: dict[str, Request] = {"c": Values("c"), "n": Ranges("n", SPLIT), "d": Values("c", distinct="c")}
FIXTURE_CONFIG = Config(buffer_docs=3, merge_factor=3)
FIXTURE_OPS: dict[str, list[Op]] = {
    "shipped_segments": [*adds(ITEMS12), ("delete", "k3"), *adds([item(1)])],
    "shipped_merged": [*adds(ITEMS12), ("flush",), ("delete", "k0"), ("merge",), *adds([item(12)])],
}
TRANSPARENT = (1, "It does not depend on how documents are spread over the buffer and segments")
SNAPSHOT = (1, "A `Searcher` is a picture of the state at the moment it was opened.")
SHIPPED = (1, "**Files saved by the shipped version of the\npackage stay readable**")
STATE = (1, "`add` for an existing key removes the old\ndocument and puts the new one at the end.")


def all_facets(s: Any, _: Any) -> Any:
    return s.facets(ALL, REQUESTS), s.facets(Term("t", "large"), REQUESTS, {"c": AnyOf(("odd",))})


def everything(pair: Pair, note: str, picture: str | None = None) -> None:
    pair.check(f"{note}: facets", all_facets, picture=picture)
    pair.check(f"{note}: search", lambda s, _: s.search(Term("t", "large"), 20), picture=picture)
    query = Bool(should=(Term("t", "large"), Phrase("t", "the big dog"), Near("t", ("dog", "days"), 3)))
    for i in (0, 1, 2, 5, 12):
        pair.check(
            f"{note}: highlight k{i}",
            lambda s, _, key=f"k{i}": s.highlight(query, key, "t", 12, 3),
            picture=picture,
        )
        pair.check(f"{note}: get k{i}", lambda s, _, key=f"k{i}": s.get(key), picture=picture)


def program(
    name: str,
    basis: tuple[int, str],
    ops: list[Op],
    checks: Callable[[Pair], None],
    config: Config = PLAIN,
    fixture: str | None = None,
) -> Case:
    def run() -> list[Problem]:
        pair = Pair(LIVE, config, fixture=fixture)
        if fixture is not None:
            for op in FIXTURE_OPS[fixture]:
                if op[0] == "add":
                    pair.model.add(*op[1:])
                elif op[0] == "delete":
                    pair.model.delete(*op[1:])
        pair.apply(ops)
        checks(pair)
        return pair.problems

    return Case(name, basis[0], basis[1], run)


def counts(total: int, even: int, odd: int, low: int) -> Callable[[Pair], None]:
    """Hand values for the plain request, and everything else against the model."""
    parity = sorted([("even", even), ("odd", odd)], key=lambda x: (-x[1], x[0]))
    requests: dict[str, Request] = {"c": Values("c"), "n": Ranges("n", SPLIT)}
    expected = {
        "c": facet(total, [p for p in parity if p[1]]),
        "n": facet(total, [(SPLIT[0], low), (SPLIT[1], total - low)]),
    }

    def check(pair: Pair) -> None:
        pair.check("hand counts", lambda s, _: s.facets(ALL, requests), expected)
        everything(pair, "after")

    return check


def test_06() -> list[Case]:
    small = Config(buffer_docs=2, merge_factor=2)

    def old(pair: Pair) -> None:
        everything(pair, "old searcher", "old")
        everything(pair, "new searcher")

    def emptied(pair: Pair) -> None:
        pair.check(
            "empty index",
            lambda s, _: s.facets(ALL, {"c": Values("c"), "n": Ranges("n", SPLIT)}),
            {"c": facet(0, []), "n": facet(0, [(SPLIT[0], 0), (SPLIT[1], 0)])},
        )

    twenty = [item(i) for i in range(20)]
    moved = ("k0", {"c": "odd", "n": 100, "t": "huge"})
    cases = [
        program("many small segments", TRANSPARENT, adds(twenty), counts(20, 10, 10, 5), small),
        program(
            "deleted documents",
            TRANSPARENT,
            [
                *adds(ITEMS12),
                ("delete", "k0"),
                ("delete", "k1"),
                ("delete", "k2"),
                ("delete", "k11"),
                ("delete", "nothing"),
            ],
            counts(8, 4, 4, 2),
            small,
        ),
        program("replaced document", STATE, [*adds(ITEMS12), *adds([moved])], counts(12, 5, 7, 4), small),
        program(
            "merged and then buffered",
            TRANSPARENT,
            [*adds(ITEMS12[:8]), ("flush",), ("merge",), *adds(ITEMS12[8:])],
            counts(12, 6, 6, 5),
        ),
        program(
            "replaced after a merge",
            STATE,
            [*adds(ITEMS12), ("merge",), *adds([moved, item(5)]), ("delete", "k6"), ("flush",)],
            counts(11, 4, 7, 4),
        ),
        program(
            "old searcher",
            SNAPSHOT,
            [*adds(ITEMS12), ("open", "old"), ("delete", "k1"), *adds([moved, item(12)]), ("merge",)],
            old,
            small,
        ),
        program(
            "saved and loaded",
            TRANSPARENT,
            [*adds(ITEMS12), ("delete", "k4"), ("reload", Config(buffer_docs=3, merge_factor=2))],
            counts(11, 5, 6, 4),
            small,
        ),
        program(
            "changed after loading",
            TRANSPARENT,
            [
                *adds(ITEMS12),
                ("reload",),
                ("delete", "k0"),
                *adds([item(12), item(1)]),
                ("flush",),
                ("reload", Config(buffer_docs=1)),
            ],
            counts(12, 6, 6, 4),
        ),
        program(
            "everything deleted",
            TRANSPARENT,
            [*adds(ITEMS12[:4]), ("flush",), *[("delete", f"k{i}") for i in range(4)]],
            emptied,
            small,
        ),
        program(
            "one key stored again and again",
            (1, "An index holds at most one document per key."),
            [*adds(ITEMS12[:4]), *adds([item(0)] * 5), ("flush",), ("delete", "k0"), *adds([item(0)])],
            counts(4, 2, 2, 4),
            small,
        ),
    ]

    def no_segment(pair: Pair) -> None:
        if (got := pair.index.segment_count()) != 0:
            pair.problems.append(Problem("segment_count after merging nothing", 0, got))
        emptied(pair)

    none_left = (9, "turns the buffer and all segments into one segment, or none if there is no document")
    cases += [
        program("merge of a new index", none_left, [("merge",)], no_segment),
        program(
            "merge after everything was deleted",
            none_left,
            [*adds(ITEMS12[:4]), ("flush",), *[("delete", f"k{i}") for i in range(4)], ("merge",)],
            no_segment,
            small,
        ),
    ]
    # The fixtures hold what FIXTURE_OPS says: 11 and 12 documents.
    cases += [
        program(
            "shipped file with segments",
            SHIPPED,
            [],
            counts(11, 6, 5, 4),
            fixture="shipped_segments",
        ),
        program("shipped file that was merged", SHIPPED, [], counts(12, 6, 6, 4), fixture="shipped_merged"),
        program(
            "shipped file changed and saved again",
            SHIPPED,
            [("delete", "k2"), *adds([item(13)]), ("merge",), ("reload",)],
            counts(11, 5, 6, 3),
            fixture="shipped_segments",
        ),
    ]
    return cases


# -- 7 to 10: highlights ------------------------------------------------------

PROSE = Schema({"t": Text(), "u": Text(), "k": Keyword(), "n": Number()})
ACTIVE = (7, "If a `Bool` is active, those of its `must` and `should` that match the document are active too")
NEVER = (7, "its `filter` and `must_not` never are")
CLAUSES = (7, "queries that differ only in `boost` are different clauses")
EQUAL = (7, "Queries that\ncompare equal are one clause, however often they occur")
EMPTY = (7, "It returns\nan empty list if there is no document `key` or it does not match the query")


def bracket(value: str, marks: Sequence[tuple[int, int]], start: int = 0, end: int | None = None) -> str:
    pieces = []
    at = start
    for a, b in marks:
        pieces.append(f"{value[at:a]}[{value[a:b]}]")
        at = b
    return "".join(pieces) + value[at : len(value) if end is None else end]


def shown(values: Sequence[str]) -> Callable[[list[Fragment]], Any]:
    """(value, score, start, the text of the fragment with marks in brackets) for every fragment."""
    return lambda found: [
        (f.value, f.score, f.start, bracket(values[f.value], f.marks, f.start, f.end)) for f in found
    ]


def marked(values: Sequence[str]) -> Callable[[list[Fragment]], Any]:
    """The values with all marks of all fragments in brackets."""
    return lambda found: [
        bracket(v, [m for f in found if f.value == i for m in f.marks]) for i, v in enumerate(values)
    ]


def lit(
    name: str,
    basis: tuple[int, str],
    values: Sequence[str],
    query: Query,
    expected: Any,
    size: int = 160,
    count: int = 3,
    schema: Schema = PROSE,
    view: Callable[[Sequence[str]], Callable[[list[Fragment]], Any]] = shown,
    extra: dict[str, Any] | None = None,
    key: str = "d",
    field: str = "t",
) -> Case:
    docs: Docs = [("d", {"t": list(values), **(extra or {})}), ("other", {"t": "beta", "u": "beta"})]
    seen = values if field == "t" or extra is None else [extra[field]]
    return directed(
        name,
        basis,
        schema,
        docs,
        lambda s, _: s.highlight(query, key, field, size, count),
        expected,
        view=view(seen),
    )


def t(word: str, boost: int = 1) -> Term:
    return Term("t", word, boost)


def any_of(*words: str) -> Bool:
    return Bool(should=tuple(t(w) for w in words))


def test_07() -> list[Case]:
    value = "alpha beta gamma delta epsilon"
    extra = {"u": "alpha zeta", "k": "x", "n": 5}

    def case(
        name: str, basis: tuple[int, str], query: Query, expected: Any, field: str = "t", key: str = "d"
    ) -> Case:
        return lit(name, basis, [value], query, expected, 1000, 1, extra=extra, field=field, key=key)

    def whole(score: int, text: str) -> list[tuple[int, int, int, str]]:
        return [(0, score, 0, text)]

    alpha = "[alpha] beta gamma delta epsilon"
    beta = "alpha [beta] gamma delta epsilon"
    gamma = "alpha beta [gamma] delta epsilon"
    return [
        case(
            "must and matching should",
            ACTIVE,
            Bool(must=(t("alpha"),), should=(t("beta"), t("zzz"))),
            whole(2, "[alpha] [beta] gamma delta epsilon"),
        ),
        case("filter is never active", NEVER, Bool(must=(t("alpha"),), filter=(t("beta"),)), whole(1, alpha)),
        case(
            "must_not is never active",
            NEVER,
            Bool(must=(t("alpha"),), must_not=(Bool(must=(t("beta"),), must_not=(t("alpha"),)),)),
            whole(1, alpha),
        ),
        case(
            "a should that does not match as a whole",
            ACTIVE,
            Bool(should=(Bool(must=(t("gamma"), t("zzz"))), t("alpha"))),
            whole(1, alpha),
        ),
        case(
            "a should excluded by its own must_not",
            ACTIVE,
            Bool(should=(Bool(must=(t("gamma"),), must_not=(t("delta"),)), t("beta"))),
            whole(1, beta),
        ),
        case(
            "nothing inside a filter is active",
            NEVER,
            Bool(must=(t("beta"),), filter=(Bool(must=(t("alpha"),), should=(t("gamma"),)),)),
            whole(1, beta),
        ),
        case(
            "should next to a filter",
            ACTIVE,
            Bool(filter=(Term("k", "x"),), should=(t("beta"), t("zz"))),
            whole(1, beta),
        ),
        case(
            "deeply nested", ACTIVE, Bool(must=(Bool(should=(Bool(must=(t("gamma"),)),)),)), whole(1, gamma)
        ),
        case(
            "other fields are no clauses",
            (
                7,
                "The **clauses** are the active queries of the kinds `Term`, `Prefix`, `Phrase` and `Near` "
                "on `field`.",
            ),
            Bool(must=(Term("u", "alpha"), t("delta"))),
            whole(1, "alpha beta gamma [delta] epsilon"),
        ),
        case(
            "the other field",
            (7, "returns pieces of the values of a `Text` field"),
            Bool(must=(Term("u", "alpha"), t("delta"))),
            whole(1, "[alpha] zeta"),
            field="u",
        ),
        case("only another field matches", (7, "on `field`"), Term("k", "x"), []),
        case("a range is no clause", (7, "on `field`"), Range("n", 5, 5), []),
        case(
            "equal queries are one clause",
            EQUAL,
            Bool(must=(t("alpha"),), should=(t("alpha"), Bool(should=(t("alpha"),)))),
            whole(1, alpha),
        ),
        case("boosts make two clauses", CLAUSES, Bool(should=(t("alpha"), t("alpha", 3))), whole(4, alpha)),
        case(
            "kinds make two clauses", EQUAL, Bool(should=(t("alpha"), Prefix("t", "alpha"))), whole(2, alpha)
        ),
        case(
            "texts that are analysed alike stay two clauses",
            EQUAL,
            Bool(should=(Phrase("t", "beta gamma"), Phrase("t", "Beta  GAMMA"))),
            whole(2, "alpha [beta] [gamma] delta epsilon"),
        ),
        case(
            "distance is part of equality",
            EQUAL,
            Bool(
                should=(
                    Phrase("t", "beta gamma"),
                    Phrase("t", "beta gamma"),
                    Near("t", ("delta",), 0),
                    Near("t", ("delta",), 0),
                    Near("t", ("delta",), 1),
                )
            ),
            whole(3, "alpha [beta] [gamma] [delta] epsilon"),
        ),
        case(
            "score is the sum of boosts",
            (
                7,
                "Its **score** is the sum of `boost` over the different clauses that mark at least one of "
                "its tokens",
            ),
            Bool(should=(t("alpha", 5), t("gamma", 2))),
            whole(7, "[alpha] beta [gamma] delta epsilon"),
        ),
        case("the document does not match", EMPTY, Bool(must=(t("alpha"), t("zzz"))), []),
        case("no such document", EMPTY, t("alpha"), [], key="nobody"),
        case("an empty Bool has no clauses", (7, "A token is *marked* if a clause marks it."), Bool(), []),
    ]


EVERY = 10**6
ANALYSED = (3, "the maximal runs of characters for which `str.isalnum()` is true")
LOWER = (3, "a *word*, the run after `str.lower()`")
RAW = (4, "matches if the field has the term `text`. The text is not analysed.")
SYNONYMS = (
    3,
    "Entries of `synonyms` are used as they are: not lowercased, not checked against the stopwords",
)
STOP = (3, "A token whose word is a stopword has a position but no term.")
PHRASE = (7, "the tokens at the positions s + q1 … s + qn of every occurrence s. (Stopwords inside a phrase")
NEAR = (7, "`Near`: every token whose position is in at least one witness.")
WITNESS = (4, "A **witness** is a list of pairwise different positions p1 … pn, one for each word")
GAP = (3, "plus 1, plus the `gap` of the")


def test_08() -> list[Case]:
    def case(
        name: str,
        basis: tuple[int, str],
        values: Sequence[str],
        query: Query,
        expected: Sequence[str],
        stop: tuple[str, ...] = (),
        syn: dict[str, tuple[str, ...]] | None = None,
        gap: int = 100,
    ) -> Case:
        schema = Schema({"t": Text(gap=gap), "u": Text()}, frozenset(stop), syn or {})
        return lit(name, basis, values, query, list(expected), EVERY, EVERY, schema, marked)

    def near(*words: str, distance: int) -> Near:
        return Near("t", words, distance)

    final = "ΟΔΟΣ".lower()
    return [
        case("term", LOWER, ["Go go GO gone"], t("go"), ["[Go] [go] [GO] gone"]),
        case("term text is not analysed", RAW, ["Go go GO gone"], any_of("Go", "gone"), ["Go go GO [gone]"]),
        case("prefix", NEAR, ["Go go GO gone"], Prefix("t", "go"), ["[Go] [go] [GO] [gone]"]),
        case(
            "stopwords have no term",
            STOP,
            ["the theory of the thing"],
            Prefix("t", "the"),
            ["the [theory] of the thing"],
            stop=("the",),
        ),
        case(
            "synonym with a space and capitals",
            SYNONYMS,
            ["nyc and NYC"],
            t("NY"),
            ["[nyc] and [NYC]"],
            syn={"nyc": ("new york", "NY")},
        ),
        case(
            "synonyms of a stopword are not added",
            (3, "At the position of every token whose word is not in `stopwords`"),
            ["of zz"],
            t("zz"),
            ["of [zz]"],
            stop=("of",),
            syn={"of": ("zz",)},
        ),
        case(
            "synonyms are not expanded again",
            SYNONYMS,
            ["a b"],
            t("c"),
            ["a [b]"],
            syn={"a": ("b",), "b": ("c",)},
        ),
        case(
            "a synonym that is a stopword is still a term",
            SYNONYMS,
            ["part of it"],
            t("of"),
            ["[part] of it"],
            stop=("of",),
            syn={"part": ("of",)},
        ),
        case(
            "capital dotted I", LOWER, ["İstanbul Istanbul"], t("İstanbul".lower()), ["[İstanbul] Istanbul"]
        ),
        case(
            "offsets after a capital dotted I",
            (3, "offsets in the value as it was given"),
            ["İİİ İx yes"],
            t("yes"),
            ["İİİ İx [yes]"],
        ),
        case(
            "sharp s is not ss", LOWER, ["Straße STRASSE ẞ"], any_of("straße", "ß"), ["[Straße] STRASSE [ẞ]"]
        ),
        case("final sigma", LOWER, ["ΟΔΟΣ οδοσ"], t(final), ["[ΟΔΟΣ] οδοσ"]),
        case(
            "what separates tokens",
            ANALYSED,
            ["foo_bar don't x² ½"],
            Prefix("t", ""),
            ["[foo]_[bar] [don]'[t] [x²] [½]"],
        ),
        case(
            "overlapping phrase occurrences",
            PHRASE,
            ["ha ha ha ho ha"],
            Phrase("t", "ha ha"),
            ["[ha] [ha] [ha] ho ha"],
        ),
        case(
            "stopword inside a phrase",
            PHRASE,
            ["cup of tea cup with tea of cup tea"],
            Phrase("t", "cup of tea"),
            ["[cup] of [tea] [cup] with [tea] of cup tea"],
            stop=("of",),
        ),
        case(
            "phrase that starts with a stopword",
            (4, "An **occurrence** is an integer s such that the field has the"),
            ["cat the"],
            Phrase("t", "the cat"),
            ["[cat] the"],
            stop=("the",),
        ),
        case(
            "phrase of stopwords never matches",
            (4, "The query matches if n > 0 and there is an occurrence."),
            ["the cat"],
            Bool(should=(Phrase("t", "the the"), t("cat"))),
            ["the [cat]"],
            stop=("the",),
        ),
        case(
            "phrase across values",
            GAP,
            ["big new", "york city"],
            Phrase("t", "new york"),
            ["big [new]", "[york] city"],
            gap=0,
        ),
        case(
            "near with a repeated word",
            WITNESS,
            ["a a x a x a"],
            near("a", "a", distance=1),
            ["[a] [a] x a x a"],
        ),
        case(
            "near marks only witnesses",
            NEAR,
            ["a x b x x a x x x b"],
            near("a", "b", distance=2),
            ["[a] x [b] x x a x x x b"],
        ),
        case("one token for two words", WITNESS, ["ab a"], near("a*", "ab*", distance=1), ["[ab] [a]"]),
        case(
            "one position cannot serve two words",
            WITNESS,
            ["ab xx"],
            Bool(should=(near("a*", "ab*", distance=9), t("xx"))),
            ["ab [xx]"],
        ),
        case("greedy assignment fails", WITNESS, ["ab ac"], near("a*", "ab", distance=1), ["[ab] [ac]"]),
        case(
            "two terms at one position are one position",
            WITNESS,
            ["tv x"],
            Bool(should=(near("tv", "television", distance=5), t("x"))),
            ["tv [x]"],
            syn={"tv": ("television",)},
        ),
        case(
            "synonyms at two positions",
            WITNESS,
            ["tv tv"],
            near("tv", "television", distance=5),
            ["[tv] [tv]"],
            syn={"tv": ("television",)},
        ),
        case(
            "bare wildcard skips stopwords",
            (4, "A word that ends in `*` *stands for* every term that starts with what is before the"),
            ["a the b c"],
            near("*", "*", "*", distance=3),
            ["[a] the [b] [c]"],
            stop=("the",),
        ),
        case(
            "positions of stopwords count for the distance",
            STOP,
            ["a the b c"],
            Bool(should=(near("*", "*", "*", distance=2), t("c"))),
            ["a the b [c]"],
            stop=("the",),
        ),
        case("witness across a gap", GAP, ["a", "b"], near("a", "b", distance=3), ["[a]", "[b]"], gap=2),
        case(
            "gap too wide for the distance",
            GAP,
            ["a", "b"],
            Bool(should=(near("a", "b", distance=2), t("b"))),
            ["a", "[b]"],
            gap=2,
        ),
        case(
            "a value without tokens adds no gap",
            (3, "A value without tokens has no effect on positions."),
            ["...", "a", "", "!!", "b"],
            near("a", "b", distance=3),
            ["...", "[a]", "", "!!", "[b]"],
            gap=2,
        ),
        case(
            "distance beyond the first witness",
            NEAR,
            ["a b b b"],
            near("a", "b", distance=1),
            ["[a] [b] b b"],
        ),
        case(
            "overlapping witnesses",
            NEAR,
            ["a b x c a"],
            near("a", "b", "c", distance=3),
            ["[a] [b] x [c] [a]"],
        ),
        case(
            "three equal words",
            WITNESS,
            ["a x a x a x x a"],
            near("a", "a", "a", distance=4),
            ["[a] x [a] x [a] x x a"],
        ),
        case(
            "single word with distance zero",
            WITNESS,
            ["a b a"],
            near("a", distance=0),
            ["[a] b [a]"],
        ),
    ]


def test_09() -> list[Case]:
    best = (7, "1. the greatest total score; among these")
    fewest = (7, "2. the fewest cores; among these")
    shortest = (7, "3. the smallest total length; among these")
    earliest = (7, "4. the earliest: write each choice as the list of its cores")
    size_limit = (7, "its length, the end of its last token minus the start of its first, is\nat most `size`")

    def case(
        name: str,
        basis: tuple[int, str],
        values: str | list[str],
        query: Query,
        size: int,
        count: int,
        expected: list[tuple[int, int, int, str]],
    ) -> Case:
        return lit(name, basis, [values] if isinstance(values, str) else values, query, expected, size, count)

    abc = any_of("aa", "bb", "cc")
    ab = any_of("aa", "bb")
    spread = "aa xx xx bb xx xx cc"
    return [
        case("score first", best, "aa xx xx xx xx xx bb cc", abc, 5, 1, [(0, 2, 18, "[bb] [cc]")]),
        case("fewer cores at equal score", fewest, "aa bb", ab, 100, 2, [(0, 2, 0, "[aa] [bb]")]),
        case("fewer cores beat shorter cores", fewest, "aa xx bb", ab, 100, 2, [(0, 2, 0, "[aa] xx [bb]")]),
        case(
            "one clause in two places scores twice",
            best,
            "aa xx aa",
            t("aa"),
            100,
            5,
            [(0, 1, 0, "[aa] xx"), (0, 1, 6, "[aa]")],
        ),
        case("shorter core", shortest, "aa xx bb yy aa bb", ab, 8, 1, [(0, 2, 12, "[aa] [bb]")]),
        case(
            "shorter core later in the value", shortest, "aa xx xx bb aa", ab, 9, 1, [(0, 2, 9, "[bb] [aa]")]
        ),
        case("earliest of equals", earliest, "aa xx xx xx aa", t("aa"), 2, 1, [(0, 1, 0, "[aa]")]),
        case(
            "earliest is decided by the end of the first core",
            earliest,
            "aa bb cc",
            abc,
            5,
            2,
            [(0, 1, 0, "[aa]"), (0, 2, 3, "[bb] [cc]")],
        ),
        case(
            "taking the best core first is wrong",
            earliest,
            "aa bb cc dd",
            any_of("aa", "bb", "cc", "dd"),
            8,
            2,
            [(0, 1, 0, "[aa]"), (0, 3, 3, "[bb] [cc] [dd]")],
        ),
        case("length equal to size", size_limit, "aa bb", ab, 5, 1, [(0, 2, 0, "[aa] [bb]")]),
        case("length one over size", size_limit, "aa bb", ab, 4, 1, [(0, 1, 0, "[aa]")]),
        case(
            "a token longer than size",
            size_limit,
            "abcdefgh ab",
            Prefix("t", "ab"),
            4,
            3,
            [(0, 1, 9, "[ab]")],
        ),
        case("every token is too long", size_limit, "aa bb", ab, 1, 3, []),
        case("count is too small", earliest, spread, abc, 2, 2, [(0, 1, 0, "[aa]"), (0, 1, 9, "[bb]")]),
        case(
            "count is larger than needed",
            fewest,
            spread,
            abc,
            2,
            100,
            [(0, 1, 0, "[aa]"), (0, 1, 9, "[bb]"), (0, 1, 18, "[cc]")],
        ),
        case(
            "a clause counts once in a core", best, "aa aa aa bb cc", abc, 8, 1, [(0, 3, 6, "[aa] [bb] [cc]")]
        ),
        case(
            "boosts weigh the clauses",
            best,
            "aa bb xx xx cc",
            Bool(should=(t("aa"), t("bb"), t("cc", 3))),
            5,
            1,
            [(0, 3, 12, "[cc]")],
        ),
        case(
            "a core stays in one value",
            (7, "A core is a run of one or more consecutive tokens of one value"),
            ["aa", "bb"],
            ab,
            100,
            1,
            [(0, 1, 0, "[aa]")],
        ),
        case(
            "ties across values",
            earliest,
            ["xx aa", "aa bb", "cc"],
            abc,
            100,
            2,
            [(0, 1, 0, "xx [aa]"), (1, 2, 0, "[aa] [bb]")],
        ),
        case(
            "splitting raises the score",
            best,
            "aa bb aa bb",
            ab,
            100,
            2,
            [(0, 2, 0, "[aa] [bb]"), (0, 2, 6, "[aa] [bb]")],
        ),
        case(
            "a core may cut a phrase",
            shortest,
            "aa bb aa bb",
            Phrase("t", "aa bb"),
            5,
            2,
            [(0, 1, 0, "[aa]"), (0, 1, 3, "[bb] [aa]")],
        ),
    ]


def test_10() -> list[Case]:
    left = (
        7,
        "`start` is the start of the earliest token that starts at or after (start of the core) "
        "\u2212 r // 2",
    )
    right = (7, "`end` is the end of the last token that ends at or before `start` + `size`")
    blocked = (7, "after the `end` of that fragment")
    cut = (7, "if there is another core after it in the same value, before the start of that core")
    brought = (7, "`marks` are the pairs (start, end) of all marked tokens in the fragment, in order.")
    escaped = (7, "its text with `html.escape` applied, and with `before` and `after`")
    eight = "aa bb cc dd ee ff gg hh"

    def case(
        name: str,
        basis: tuple[int, str],
        value: str,
        word: str,
        size: int,
        count: int,
        expected: list[tuple[int, str]],
    ) -> Case:
        full = [(0, 1, start, text) for start, text in expected]
        return lit(name, basis, [value], t(word), full, size, count)

    def html(
        name: str,
        basis: tuple[int, str],
        values: list[str],
        word: str,
        expected: list[tuple[int, str]],
        size: int = 1000,
        tags: tuple[str, ...] = (),
    ) -> Case:
        def call(s: Any, render: Any) -> Any:
            found = s.highlight(t(word), "d", "t", size, 1)
            return [(f.value, render(values[f.value], f, *tags)) for f in found]

        return directed(name, basis, PROSE, [("d", {"t": values})], call, expected)

    def alone(name: str, value: str, fragment: Fragment, expected: str, *tags: str) -> Case:
        return directed(
            name, escaped, PROSE, [("d", {"t": value})], lambda _, r: r(value, fragment, *tags), expected
        )

    return [
        case("extends to both sides", left, eight, "dd", 10, 1, [(6, "cc [dd] ee")]),
        case("odd room", left, eight, "dd", 11, 1, [(6, "cc [dd] ee ff")]),
        case("even room with a spare character", right, eight, "dd", 9, 1, [(6, "cc [dd] ee")]),
        case("first token of the value", right, eight, "aa", 20, 1, [(0, "[aa] bb cc dd ee ff gg")]),
        case("unused room is not moved to the left", left, eight, "hh", 20, 1, [(12, "ee ff gg [hh]")]),
        case(
            "the fragment before blocks the left",
            blocked,
            "aa qq cc qq ee ff gg hh",
            "qq",
            10,
            2,
            [(0, "aa [qq] cc"), (9, "[qq] ee ff")],
        ),
        case(
            "the next core blocks the right",
            cut,
            "qq bb cc qq",
            "qq",
            100,
            2,
            [(0, "[qq] bb cc"), (9, "[qq]")],
        ),
        case(
            "left extension ends at the previous fragment",
            blocked,
            "qq bb cc dd ee qq",
            "qq",
            20,
            2,
            [(0, "[qq] bb cc dd ee"), (15, "[qq]")],
        ),
        case(
            "extension brings further marks", brought, "aa qq cc qq ee", "qq", 12, 1, [(0, "aa [qq] cc [qq]")]
        ),
        html(
            "everything is escaped",
            escaped,
            ["a<b> & \"c\" 'd' cc"],
            "cc",
            [(0, "a&lt;b&gt; &amp; &quot;c&quot; &#x27;d&#x27; <em>cc</em>")],
        ),
        html(
            "tags are not escaped", escaped, ["x<y"], "y", [(0, 'x&lt;<b a="1">y&')], tags=('<b a="1">', "&")
        ),
        html(
            "only the text of the fragment",
            escaped,
            ["<<x>> hit <<y>>"],
            "hit",
            [(0, "<em>hit</em>")],
            size=3,
        ),
        html("punctuation inside", escaped, ["hit, miss."], "hit", [(0, "<em>hit</em>, miss")]),
        html(
            "value counts values without tokens",
            (7, "`value` is the index of the value among the values of the field"),
            ["", "...", "one hit"],
            "hit",
            [(2, "one <em>hit</em>")],
        ),
        html(
            "offsets refer to the given value",
            escaped,
            ["İİ x<> hit"],
            "hit",
            [(0, "İİ x&lt;&gt; <em>hit</em>")],
        ),
        alone("a fragment without marks", "a<b", Fragment(0, 0, 3, (), 0), "a&lt;b"),
        alone(
            "touching marks",
            "a&b c",
            Fragment(0, 0, 5, ((0, 1), (2, 3)), 1),
            "(a)&amp;(b) c",
            "(",
            ")",
        ),
    ]


# -- 11: errors and the old interface -----------------------------------------

ERRORS = Schema({"t": Text(), "k": Keyword(), "n": Number()}, stopwords=frozenset({"the"}))
SOME: Docs = [("d", {"t": "aa bb", "k": "x", "n": 1}), ("e", {"t": "bb", "k": "y/z"})]
ANYWHERE = (4, "anywhere in the query, whatever the index contains")
BAD_REQUEST = (6, "`QueryError` is raised for an unknown field or one of the wrong kind in a request")
BAD_HIGHLIGHT = (
    7,
    "`QueryError` is raised if the field is unknown or not `Text`, or if\n`size` or `count` is below 1.",
)
NOTHING = (2, "`add(key, fields)` raises `DocumentError`, and changes nothing")
SCORE = (5, "The **score** is `round(weight, 6)`")


def refused(name: str, basis: tuple[int, str], calls: list[Callable[[Any], Any]]) -> Case:
    """Every call raises QueryError, on an empty index and on one with documents."""

    def run() -> list[Problem]:
        problems: list[Problem] = []
        for label, docs in (("empty", []), ("filled", SOME)):
            pair = Pair(ERRORS).apply(adds(docs))
            for i, call in enumerate(calls):
                pair.check(f"{label} index, call {i}", lambda s, _, f=call: f(s), QueryError)
            problems.extend(pair.problems)
        return problems

    return Case(name, basis[0], basis[1], run)


def bad_query(name: str, query: Query) -> Case:
    return refused(
        f"refused query: {name}",
        ANYWHERE,
        [
            lambda s: s.count(query),
            lambda s: s.search(query),
            lambda s: s.facets(query, {}),
            lambda s: s.highlight(query, "d", "t"),
            lambda s: s.highlight(query, "nobody", "t"),
        ],
    )


def test_11() -> list[Case]:
    bad: Query = Term("zz", "a")
    miss = Term("t", "nothing")
    cases = [
        bad_query("unknown field", bad),
        bad_query("term on numbers", Term("n", "1")),
        bad_query("prefix on numbers", Prefix("n", "1")),
        bad_query("phrase on keywords", Phrase("k", "x")),
        bad_query("near on keywords", Near("k", ("x",), 1)),
        bad_query("range on text", Range("t", 1, 2)),
        bad_query("near without words", Near("t", (), 1)),
        bad_query("near with nine words", Near("t", ("a",) * 9, 100)),
        bad_query("negative distance", Near("t", ("aa",), -1)),
        bad_query("hidden in must_not and filter", Bool(must_not=(Bool(filter=(bad,)),))),
        bad_query("after a must that does not match", Bool(must=(miss, bad))),
        bad_query("in a should that is not needed", Bool(must=(miss,), should=(bad,))),
    ]
    calls: list[tuple[str, dict[str, Request], dict[str, Selection]]] = [
        ("unknown request field", {"r": Values("zz")}, {}),
        ("values of text", {"r": Values("t")}, {}),
        ("tree of numbers", {"r": Tree("n")}, {}),
        ("ranges of keywords", {"r": Ranges("k", ())}, {}),
        ("unknown distinct field", {"r": Values("k", distinct="zz")}, {}),
        ("distinct numbers", {"r": Ranges("n", (), distinct="n")}, {}),
        ("distinct text", {"r": Tree("k", distinct="t")}, {}),
        ("limit zero", {"r": Values("k", limit=0)}, {}),
        ("negative tree limit", {"r": Tree("k", limit=-1)}, {}),
        ("min_count zero", {"r": Values("k", min_count=0)}, {}),
        ("tree min_count zero", {"r": Tree("k", min_count=0)}, {}),
        ("second request is bad", {"a": Values("k"), "b": Values("t")}, {}),
        ("unknown selection field", {}, {"zz": AnyOf(("x",))}),
        ("any of on numbers", {"r": Values("k")}, {"n": AnyOf(("x",))}),
        ("below on text", {}, {"t": Below(("x",))}),
        ("within on keywords", {"r": Values("k")}, {"k": Within(())}),
    ]
    cases += [
        refused(
            f"refused facets: {name}",
            BAD_REQUEST,
            [lambda s, r=requests, c=selections: s.facets(ALL, r, c)],
        )
        for name, requests, selections in calls
    ]
    cases += [
        refused(
            f"refused highlight: {name}",
            BAD_HIGHLIGHT,
            [
                lambda s, f=field, a=size, b=count: s.highlight(Term("t", "aa"), "d", f, a, b),
                lambda s, f=field, a=size, b=count: s.highlight(Term("t", "aa"), "nobody", f, a, b),
                lambda s, f=field, a=size, b=count: s.highlight(miss, "d", f, a, b),
            ],
        )
        for name, field, size, count in (
            ("unknown field", "zz", 9, 1),
            ("keyword field", "k", 9, 1),
            ("number field", "n", 9, 1),
            ("size zero", "t", 0, 1),
            ("count zero", "t", 9, 0),
        )
    ]
    cases.append(
        refused(
            "refused search: limit below 1",
            (5, "a `limit` below 1 raises `QueryError`"),
            [
                lambda s: s.search(ALL, 0),
                lambda s: s.search(Term("t", "bb"), -1),
                lambda s: s.search(miss, 0),
            ],
        )
    )
    return cases + old_interface()


def old_interface() -> list[Case]:
    def case(name: str, basis: tuple[int, str], ops: list[Op], checks: Callable[[Pair], None]) -> Case:
        def run() -> list[Problem]:
            pair = Pair(ERRORS, Config(buffer_docs=2, merge_factor=2)).apply(ops)
            checks(pair)
            return pair.problems

        return Case(name, basis[0], basis[1], run)

    def state(pair: Pair) -> None:
        for query in (ALL, Term("t", "bb"), Term("k", "x"), Range("n", 0, 5)):
            pair.check(f"count {query}", lambda s, _, q=query: s.count(q))
            pair.check(f"search {query}", lambda s, _, q=query: s.search(q, 50))
        for key in ("d", "e", "f"):
            pair.check(f"get {key}", lambda s, _, k=key: s.get(k))

    wrong: list[dict[str, Any]] = [
        {"zz": "a"},
        {"t": 1},
        {"k": ["x", 2]},
        {"n": "1"},
        {"n": True},
        {"n": [1, False]},
        {"n": 1.5},
        {"t": None},
        {"t": "fine", "n": "not"},
        {"k": [["x"]]},
    ]
    failed: list[Op] = [("bad", key, fields) for key in ("d", "f") for fields in wrong]

    def unshared(pair: Pair) -> None:
        values = ["aa", "cc"]
        numbers = [7]
        for target in (pair.index, pair.model):
            target.add("m", {"t": values, "n": numbers})
        values.append("zz")
        numbers[0] = 8
        searcher = pair.index.searcher()
        first = searcher.get("m")
        assert first is not None, "the stored document is gone"
        first["t"].append("yy")
        first.pop("n")
        got = searcher.get("m")
        if got != {"t": ["aa", "cc"], "n": [7]}:
            pair.problems.append(Problem("shared objects", {"t": ["aa", "cc"], "n": [7]}, got))

    def hits(query: Query, limit: int, expected: list[Hit]) -> Callable[[Pair], None]:
        return lambda pair: pair.check("search", lambda s, _: s.search(query, limit), expected)

    def answer(call: Callable[[Any], Any], expected: Any) -> Callable[[Pair], None]:
        return lambda pair: pair.check("answer", lambda s, _: call(s), expected)

    same = [("add", key, {"t": "aa", "k": "x"}) for key in "abcd"]
    weighted: list[Op] = [
        ("add", "a", {"t": "aa aa bb"}),
        ("add", "b", {"t": "aa"}),
        ("add", "c", {"t": "cc dd ee ff"}),
        ("add", "d", {"k": "x"}),
    ]
    mixed = [
        *adds(SOME),
        ("add", "f", {"t": ["the aa bb", "aa the cc bb"], "k": ["y/z", ""], "n": [-3, 9]}),
        ("add", "g", {"t": "aa bb aa bb", "n": 4}),
        ("add", "d", {"t": "cc aa", "k": "x", "n": 2}),
        ("delete", "e"),
        ("add", "h", {"t": "bb aa", "k": "yz"}),
    ]
    queries: list[Query] = [
        Term("t", "aa"),
        Prefix("t", "c"),
        Prefix("k", "y"),
        Term("k", ""),
        Phrase("t", "aa bb"),
        Phrase("t", "aa the cc"),
        Near("t", ("aa", "bb"), 1, boost=3),
        Range("n", None, 2),
        Bool(must=(Term("t", "aa"),), should=(Term("t", "cc", boost=2),), must_not=(Term("k", "yz"),)),
        Bool(filter=(Term("t", "aa"),), should=(Prefix("t", "c"),)),
        Bool(should=(Phrase("t", "bb aa"), Range("n", 4, None))),
    ]

    def regression(pair: Pair) -> None:
        for query in queries:
            pair.check(f"count {query}", lambda s, _, q=query: s.count(q))
            for limit in (1, 3, 100):
                pair.check(f"search {query} {limit}", lambda s, _, q=query, n=limit: s.search(q, n))
        state(pair)

    # idf("aa"): N = 3, df = 2; A = (3 + 1 + 4) / 3; document a has f = 2, L = 3; document b f = 1, L = 1.
    scored = [Hit("a", 0.624307), Hit("b", 0.631455)]
    return [
        case("a failed add changes nothing", NOTHING, [*adds(SOME), *failed], state),
        case(
            "get of a document without values",
            (
                2,
                "`get(key)` is a new dict with a list of values for each field that has at\n"
                "least one, or None.",
            ),
            [("add", "d", {"t": [], "n": []}), ("add", "e", {})],
            lambda p: p.check("get", lambda s, _: [s.get("d"), s.get("e"), s.get("f")], [{}, {}, None]),
        ),
        case(
            "single values become lists and keep duplicates",
            (2, "The **values** of a field are kept in order;\nequal ones are kept too."),
            [("add", "d", {"t": "b a", "k": ["z", "a", "z"], "n": 3})],
            answer(lambda s: s.get("d"), {"t": ["b a"], "k": ["z", "a", "z"], "n": [3]}),
        ),
        case(
            "nothing is shared with the caller",
            (2, "The index does not share mutable objects with the caller."),
            [],
            unshared,
        ),
        case(
            "equal scores are in state order",
            (5, "equal scores in the order of the state"),
            [*same, ("add", "b", {"t": "aa", "k": "x"})],
            hits(Prefix("t", "a"), 10, [Hit(k, 1.0) for k in "acdb"]),
        ),
        case(
            "limit cuts after ordering",
            (5, "`search(query, limit)` returns the first `limit` matching documents by"),
            [*same],
            hits(Near("t", ("aa",), 0, boost=2), 2, [Hit("a", 2.0), Hit("b", 2.0)]),
        ),
        case(
            "term score",
            SCORE,
            weighted,
            hits(Term("t", "aa"), 10, sorted(scored, key=lambda h: -h.score)),
        ),
        case(
            "scores do not see deleted documents",
            SCORE,
            [("add", "z", {"t": "aa aa aa aa"}), *weighted, ("flush",), ("delete", "z")],
            hits(Term("t", "aa"), 10, sorted(scored, key=lambda h: -h.score)),
        ),
        case("search and count against the model", SCORE, mixed, regression),
        case(
            "delete reports whether the key existed",
            (2, "`delete(key)` returns whether the key existed."),
            [*adds(SOME), ("delete", "d"), ("delete", "d"), ("delete", "none"), ("flush",), ("delete", "e")],
            state,
        ),
        case(
            "words from one to eight and distance zero are fine",
            (4, "`Near(field, words, distance)` has 1 to 8 `words`."),
            adds(SOME),
            answer(
                lambda s: [s.count(Near("t", ("aa",), 0)), s.count(Near("t", ("*",) * 8, 10**12))], [1, 0]
            ),
        ),
    ]
