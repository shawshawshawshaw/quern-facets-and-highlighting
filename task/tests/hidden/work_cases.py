"""Tests 12-14: the limits of section 8. Every case prints its work and the ratio to the limit."""

from __future__ import annotations

import functools
import json
import os
import random
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import IO, Any

import oracle
from harness import PLAIN, Case, Problem
from limits import CPU_SECONDS, MEMORY_GROWTH
from model import Core, Doc
from quern.api import (
    AnyOf,
    Below,
    Bool,
    Config,
    Keyword,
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
    Within,
)
from work import facets_limit, highlight_limit, measure

FACETS = (
    8,
    "**`facets`** takes at most twice the work of a call of `count(query)` on the same searcher "
    "just before it",
)
BEYOND = (8, "It does not depend on how many documents or different values the index has beyond that.")
HIGHLIGHT = (8, "**`highlight`** takes at most")
FLAT = (8, "It does not depend on `size`, on `count`, on `distance` or on the number of other documents.")
BUILTIN = (
    8,
    "no call that the limits cover, on up to 100 000 documents or tokens, takes\nmore than 60 seconds of "
    "processor time, or makes the process grow by more than 1 GB.",
)
ALL = Bool()

Generator = Callable[[], Iterable[tuple[str, dict[str, Any]]]]


def report(name: str, work: int, limit: float, detail: str) -> list[Problem]:
    ratio = work / limit
    print(f"WORK {name}: work={work} limit={limit:.0f} ratio={ratio:.3f} | {detail}", flush=True)
    if ratio > 1:
        return [Problem(f"work over the limit ({detail})", f"<= {limit:.0f}", f"stopped at {work}")]
    return []


def stored(fields: dict[str, Any]) -> Doc:
    doc = {k: [v] if isinstance(v, str | int) else list(v) for k, v in fields.items()}
    return {k: v for k, v in doc.items() if v}


@functools.lru_cache(maxsize=1)
def built(schema_key: int, docs: Generator, config: Config, deleted: int) -> tuple[Any, list[Doc], int]:
    """An index and the state it holds. Only the last one is kept."""
    import quern

    index = quern.Index(SCHEMAS[schema_key], config)
    state: dict[str, Doc] = {}
    for key, fields in docs():
        index.add(key, fields)
        state.pop(key, None)
        state[key] = stored(fields)
    for key in list(state)[:deleted]:
        index.delete(key)
        del state[key]
    index.flush()
    return index, list(state.values()), index.segment_count()


SCHEMAS: list[Schema] = []


def facets_case(
    name: str,
    basis: tuple[int, str],
    schema: Schema,
    docs: Generator,
    requests: dict[str, Request],
    selections: dict[str, Selection] | None = None,
    query: Query = ALL,
    config: Config = PLAIN,
    deleted: int = 0,
) -> Case:
    chosen = selections or {}
    if schema not in SCHEMAS:
        SCHEMAS.append(schema)

    def run() -> list[Problem]:
        index, state, segments = built(SCHEMAS.index(schema), docs, config, deleted)
        matching = [d for d in state if oracle.Marker(schema, d).matches(query)]
        expected = oracle.facets(matching, requests, chosen)
        n, q, w, y = oracle.facet_shape(matching, requests, chosen)
        searcher = index.searcher()
        searcher.count(query)
        count_work, counted = measure(lambda: searcher.count(query))
        limit = facets_limit(count_work, segments, n, q, w, y)
        work, got = measure(lambda: searcher.facets(query, requests, chosen), limit)
        detail = f"count={count_work} n={n} q={q} w={w} y={y} S={segments}"
        problems = report(name, work, limit, detail)
        if counted != n:
            problems.append(Problem("count", n, counted))
        if not problems and got != expected:
            wrong = [k for k in expected if got.get(k) != expected[k]] or sorted(got)
            problems.append(
                Problem(f"result of request {wrong[0]}", expected.get(wrong[0]), got.get(wrong[0]))
            )
        return problems

    return Case(name, basis[0], basis[1], run)


# -- 12: the work of facets ---------------------------------------------------

NUMERIC = Schema({"n": Number(), "m": Number(), "b": Keyword(), "g": Keyword()})


def numbered(count: int, per_doc: int, low: int, high: int) -> Generator:
    @functools.cache
    def docs() -> list[tuple[str, dict[str, Any]]]:
        rng = random.Random(count * 31 + per_doc + high)
        return [
            (
                f"k{i}",
                {
                    "n": [rng.randrange(low, high) for _ in range(per_doc)],
                    "m": [rng.randrange(low, high) for _ in range(per_doc)],
                    "b": f"b{i % 7}",
                    "g": f"g{rng.randrange(200)}",
                },
            )
            for i in range(count)
        ]

    return docs


def random_spans(count: int, top: int, seed: int) -> tuple[Span, ...]:
    """Wide spans that overlap heavily."""
    rng = random.Random(seed)
    return tuple(Span(rng.randrange(top // 2), rng.randrange(top // 2, top + 1)) for _ in range(count))


def wide_fields(fields: int, docs: int) -> tuple[Schema, Generator, dict[str, Request], dict[str, Selection]]:
    """One request and one selection on each field; a document fails a selection one time in a thousand."""
    kinds = [("values", "tree", "ranges")[i % 3] for i in range(fields)]
    names = [f"f{i:03}" for i in range(fields)]
    schema = Schema({f: Number() if k == "ranges" else Keyword() for f, k in zip(names, kinds, strict=True)})

    @functools.cache
    def make() -> list[tuple[str, dict[str, Any]]]:
        rng = random.Random(fields)
        result = []
        for i in range(docs):
            doc: dict[str, Any] = {}
            for name, kind in zip(names, kinds, strict=True):
                x = 9 if rng.random() < 0.001 else rng.randrange(3)
                doc[name] = x if kind == "ranges" else f"v{x}" if kind == "values" else f"v{x}/w{i % 2}"
            result.append((f"k{i}", doc))
        return result

    requests: dict[str, Request] = {}
    selections: dict[str, Selection] = {}
    for name, kind in zip(names, kinds, strict=True):
        if kind == "values":
            requests[name] = Values(name)
            selections[name] = AnyOf(("v0", "v1", "v2"))
        elif kind == "tree":
            requests[name] = Tree(name)
            selections[name] = Below(("v0", "v1", "v2"))
        else:
            requests[name] = Ranges(name, (Span(0, 2), Span(2, None)))
            selections[name] = Within((Span(0, 3),))
    return schema, make, requests, selections


SPARSE = Schema({"tag": Keyword(), "v": Keyword(), "p": Keyword(), "g": Keyword(), "n": Number()})


@functools.cache
def sparse_docs() -> list[tuple[str, dict[str, Any]]]:
    """100 000 documents, more than 100 000 different values, 20 documents tagged rare."""
    return [
        (
            f"k{i}",
            {
                "tag": "rare" if i % 5000 == 0 else "common",
                "v": [f"v{2 * i}", f"v{2 * i + 1}"],
                "p": f"a{i % 3}/b{i}",
                "g": f"g{i}",
                "n": [3 * i, 3 * i + 1],
            },
        )
        for i in range(100_000)
    ]


SPARSE_REQUESTS: dict[str, Request] = {
    "v": Values("v", limit=5),
    "tree": Tree("p"),
    "deeper": Tree("p", under="a1"),
    "ranges": Ranges("n", (Span(None, 90_000), Span(90_000, None), Span(0, 1))),
    "distinct": Values("tag", distinct="g"),
}
SPARSE_SELECTIONS: dict[str, Selection] = {
    "v": AnyOf(tuple(f"v{2 * i}" for i in range(0, 100_000, 10_000))),
    "n": Within((Span(None, 200_000),)),
}

DEEP = Schema({"p": Keyword(), "o": Keyword(), "b": Keyword()})


@functools.cache
def deep_docs() -> list[tuple[str, dict[str, Any]]]:
    rng = random.Random(30)
    paths = ["/".join(f"{'s' if d < 10 else j % 9}{d}" for d in range(29)) + f"/leaf{j}" for j in range(200)]
    return [
        (f"k{i}", {"p": rng.sample(paths, 2), "o": rng.sample(paths, 2), "b": f"b{i % 5}"})
        for i in range(2500)
    ]


MANY = Schema({"v": Keyword(), "g": Keyword(), "n": Number()})


def crossed(docs: int, values: int, groups: int) -> Generator:
    @functools.cache
    def make() -> list[tuple[str, dict[str, Any]]]:
        rng = random.Random(docs + values + groups)
        return [
            (
                f"k{i}",
                {
                    "v": rng.sample([f"v/{j}" for j in range(2 * values)], values),
                    "g": rng.sample([f"g{j}" for j in range(2 * groups)], groups),
                    "n": rng.sample(range(100), min(values, 100)),
                },
            )
            for i in range(docs)
        ]

    return make


EMPTY = Schema({"b": Keyword(), "n": Number()} | {f"f{i:03}": Keyword() for i in range(300)})


def test_12() -> list[Case]:
    spans = random_spans(3000, 1000, 1)
    overlapping = numbered(20_000, 3, 0, 1000)
    identical = numbered(5000, 3, 0, 3)
    narrow = tuple(Span(a % 3, a % 3 + 1 + a % 2) for a in range(3000))
    cases = [
        facets_case("3000 overlapping spans", FACETS, NUMERIC, overlapping, {"r": Ranges("n", spans)}),
        facets_case(
            "3000 overlapping spans with distinct",
            FACETS,
            NUMERIC,
            overlapping,
            {"r": Ranges("n", spans, distinct="g")},
        ),
        facets_case(
            "selection of 3000 spans that few numbers pass",
            FACETS,
            NUMERIC,
            numbered(5000, 3, 400, 1000),
            {"r": Values("b")},
            {"n": Within(random_spans(3000, 420, 2))},
        ),
        facets_case(
            "numbers that are nearly all equal",
            FACETS,
            NUMERIC,
            identical,
            {"r": Ranges("n", narrow), "d": Ranges("n", narrow, distinct="g")},
            {"m": Within(narrow)},
        ),
        facets_case(
            "more spans than numbers",
            FACETS,
            NUMERIC,
            numbered(5, 2, 0, 1000),
            {"r": Ranges("n", spans)},
            {"m": Within(spans)},
        ),
    ]
    for fields, docs in ((30, 2000), (100, 400)):
        schema, make, requests, selections = wide_fields(fields, docs)
        cases.append(
            facets_case(
                f"{fields} requests and {fields} selections", FACETS, schema, make, requests, selections
            )
        )
    cases += [
        facets_case(
            "2000 requests and no document",
            FACETS,
            EMPTY,
            lambda: [],
            {f"v{i}": Values("b") for i in range(1000)} | {f"r{i}": Ranges("n", ()) for i in range(1000)},
        ),
        facets_case(
            "2000 requests, 300 selections and one document",
            FACETS,
            EMPTY,
            lambda: [("k", {"b": "x/y", "n": 1, "f000": "a"})],
            {f"v{i}": Tree("b", distinct="b") for i in range(2000)},
            {f"f{i:03}": AnyOf(("a",)) for i in range(300)},
        ),
        facets_case(
            "20 matches among 100 000 documents",
            BEYOND,
            SPARSE,
            sparse_docs,
            SPARSE_REQUESTS,
            SPARSE_SELECTIONS,
            query=Term("tag", "rare"),
        ),
        facets_case(
            "no match among 100 000 documents",
            BEYOND,
            SPARSE,
            sparse_docs,
            SPARSE_REQUESTS,
            SPARSE_SELECTIONS,
            query=Term("tag", "absent"),
        ),
        facets_case(
            "deep paths in trees",
            FACETS,
            DEEP,
            deep_docs,
            {
                "top": Tree("p"),
                "middle": Tree("p", under="/".join(f"s{d}" for d in range(10))),
                "none": Tree("p", under="s0/s1/nothing"),
            },
        ),
        facets_case(
            "thousands of nodes below",
            FACETS,
            DEEP,
            deep_docs,
            {"r": Values("b")},
            {"o": Below((*(f"s0/s1/x{i}" for i in range(3000)), "/".join(f"s{d}" for d in range(10))))},
        ),
        facets_case(
            "30 values times 30 distinct values",
            FACETS,
            MANY,
            crossed(200, 30, 30),
            {
                "v": Values("v", distinct="g"),
                "t": Tree("v", distinct="g"),
                "r": Ranges("n", (Span(0, 50), Span(25, 75), Span(50, None)), distinct="g"),
            },
        ),
        facets_case(
            "one value and 300 distinct values",
            FACETS,
            MANY,
            crossed(600, 1, 300),
            {"v": Values("v", distinct="g"), "t": Tree("v", under="v", distinct="g")},
        ),
        facets_case(
            "a thousand segments",
            FACETS,
            NUMERIC,
            numbered(1000, 2, 0, 50),
            {"r": Ranges("n", random_spans(20, 50, 3)), "b": Values("b"), "d": Values("b", distinct="g")},
            {"m": Within((Span(0, 25),))},
            config=Config(buffer_docs=1, merge_factor=1000),
        ),
        facets_case(
            "nearly all matches were deleted",
            BEYOND,
            NUMERIC,
            numbered(20_000, 1, 0, 1000),
            {"r": Ranges("n", spans[:20]), "b": Values("b"), "d": Values("b", distinct="g")},
            deleted=19_980,
        ),
        cpu_case("cpu: 50 000 documents and 30 000 spans", "facets"),
    ]
    return cases


# -- 13 and 14: the work of highlight -----------------------------------------

PAGE = Schema({"t": Text(), "o": Text(), "k": Keyword()})
NUMBERED = Schema({"t": Text(), "n": Number()})
MANY_TERMS = Schema({"t": Text()}, synonyms={"x": tuple(f"s{i}" for i in range(60))})
SYNONYMS = Schema({"t": Text()}, synonyms={"x": tuple(f"s{i}" for i in range(8))})


def highlight_case(
    name: str,
    basis: tuple[int, str],
    values: str | list[str],
    query: Query,
    size: int = 160,
    count: int = 3,
    schema: Schema = PAGE,
    others: int = 0,
    extra: dict[str, Any] | None = None,
    cores: Callable[[], list[tuple[Core, int]]] | None = None,
) -> Case:
    """The measured call is the first one of a new searcher."""

    def run() -> list[Problem]:
        import quern

        doc = stored({"t": values, **(extra or {})})
        index = quern.Index(schema)
        for i in range(others):
            index.add(f"k{i}", {"t": f"aa bb w{i} cc"})
        index.add("d", doc)
        index.flush()
        segments = index.segment_count()
        truth = oracle.Highlighting(schema, doc, query, "t")
        if cores is None:
            expected = truth.fragments(size, count)
        else:
            expected = oracle.fragments(truth.tokens, truth.marked, cores(), size)
        t, u, g = oracle.highlight_shape(schema, doc, query)
        m, c = len(truth.marked), truth.c
        searcher = index.searcher()
        limit = highlight_limit(segments, t, u, g, m, c)
        work, got = measure(lambda: searcher.highlight(query, "d", "t", size, count), limit)
        problems = report(name, work, limit, f"t={t} u={u} g={g} m={m} c={c} S={segments}")
        if not problems and got != expected:
            first = next(
                (i for i, (a, b) in enumerate(zip(expected, got, strict=False)) if a != b),
                min(len(expected), len(got)),
            )
            problems.append(
                Problem(
                    f"{len(got)} fragments, {len(expected)} expected, first difference at {first}",
                    expected[first : first + 2],
                    got[first : first + 2],
                )
            )
        return problems

    return Case(name, basis[0], basis[1], run)


def t(word: str, boost: int = 1) -> Term:
    return Term("t", word, boost)


def near(words: Sequence[str], distance: int, boost: int = 1) -> Near:
    return Near("t", tuple(words), distance, boost)


def repeated(text: str, times: int) -> str:
    return " ".join([text] * times)


def nested(levels: int, leaves: int) -> Query:
    query: Query = Bool(should=(*(t(f"q{i}") for i in range(leaves)), t("aa")))
    for _ in range(levels):
        query = Bool(must=(query,))
    return query


def test_13() -> list[Case]:
    eight = "a b c d e f g h".split()
    cycle = repeated("a b c d e f g h", 1000)
    words = " ".join(f"w{i}" for i in range(20_000))
    misses = [Prefix("t", f"zz{i}") for i in range(398)] + [Prefix("t", "w1999"), Prefix("t", "w777")]
    terms = [t(f"q{i}") for i in range(397)] + [t("w5"), t("w10000"), t("w19999")]
    rare = [repeated("a b c d e f g", 900), "h", repeated("a b c d e f g", 900), "h a"]
    wild = ["*", "a*", "ab*", "abc*", "abcd*", "a*", "*", "ab*"]
    alike = " ".join(f"abcd{i}" for i in range(5000))
    sevens = repeated("a", 5000)
    return [
        highlight_case("400 prefixes and 400 terms", HIGHLIGHT, words, Bool(should=(*misses, *terms))),
        highlight_case("near: eight words, any distance", FLAT, cycle, near(eight, 10**9)),
        highlight_case("near: eight equal words", HIGHLIGHT, sevens, near(["a"] * 8, 7)),
        highlight_case(
            "near: eight equal words, no witness",
            HIGHLIGHT,
            sevens + " b",
            Bool(should=(near(["a"] * 8, 6), t("b"))),
        ),
        highlight_case("near: wildcards for the same tokens", HIGHLIGHT, alike, near(wild, 7)),
        highlight_case("near: wildcards, any distance", FLAT, alike, near(wild, 10**18)),
        highlight_case("near: one word is almost always missing", HIGHLIGHT, " ".join(rare), near(eight, 20)),
        highlight_case(
            "near: distances from zero to huge",
            FLAT,
            repeated("a b c d e f g h", 500),
            Bool(should=tuple(near(eight, d) for d in (0, 6, 7, 8, 100, 10**18))),
        ),
        highlight_case(
            "near: every token has eight synonyms",
            HIGHLIGHT,
            repeated("x", 3000),
            near([f"s{i}" for i in range(8)], 7),
            schema=SYNONYMS,
        ),
        highlight_case(
            "every token has sixty synonyms, forty prefixes",
            HIGHLIGHT,
            repeated("x", 300),
            Bool(should=tuple(Prefix("t", "s", i + 1) for i in range(40))),
            schema=MANY_TERMS,
        ),
        highlight_case(
            "2000 ranges over 5000 numbers",
            HIGHLIGHT,
            "aa bb cc",
            Bool(should=(t("aa"), *(Range("n", 2 * i + 1, 2 * i + 1) for i in range(2000)))),
            schema=NUMBERED,
            extra={"n": list(range(0, 10_000, 2))},
        ),
        highlight_case(
            "400 leaves on another field",
            HIGHLIGHT,
            "aa bb cc",
            Bool(should=(t("aa"), *(Term("o", f"q{i}") for i in range(400)))),
            extra={"o": words},
        ),
        highlight_case("2000 leaves under 48 levels", HIGHLIGHT, repeated("aa bb", 50), nested(48, 2000)),
        highlight_case(
            "a short document among 100 000",
            FLAT,
            "aa bb cc aa dd",
            Bool(should=(t("aa"), Prefix("t", "w"), Phrase("t", "bb cc"), near(["aa", "dd"], 2))),
            others=100_000,
        ),
        highlight_case(
            "a long document with three marks",
            FLAT,
            repeated("o", 13_000) + " aa " + repeated("o", 13_000) + " aa " + repeated("o", 13_000) + " aa",
            t("aa"),
            size=10**9,
            count=1000,
        ),
        highlight_case(
            "a phrase over repeated words",
            HIGHLIGHT,
            repeated("a a a a b", 1500),
            Phrase("t", "a a a a b a a"),
        ),
    ]


def periodic(marks: int, period: int, size: int, count: int) -> Callable[[], list[tuple[Core, int]]]:
    """The answer for ``marks`` two-letter tokens that cycle through ``period`` terms, all boosts 1.

    A core scores its number of tokens up to ``period``. With room for every token, the fewest
    cores are used and the earliest choice puts the short one first; otherwise ``count`` full
    cores from the start are best.
    """

    def cores() -> list[tuple[Core, int]]:
        longest = min(period, (size + 1) // 3)
        if longest == 0:
            return []
        if count * longest <= marks:
            runs = [(i * longest, longest) for i in range(count)]
        else:
            number = -(-marks // longest)
            first = marks - longest * (number - 1)
            runs = [(0, first)] + [(first + i * longest, longest) for i in range(number - 1)]
        return [((0, 3 * a, 3 * (a + n) - 1), n) for a, n in runs]

    return cores


LETTERS = ["aa", "bb", "cc", "dd", "ee", "ff", "gg", "hh"]


def cycling(name: str, marks: int, period: int, size: int, count: int, boost: int = 1) -> Case:
    text = " ".join(LETTERS[i % period] for i in range(marks))
    query = Bool(should=tuple(t(w, boost) for w in LETTERS[:period]))
    base = periodic(marks, period, size, count)
    return highlight_case(
        name,
        FLAT,
        text,
        query,
        size,
        count,
        cores=lambda: [(core, score * boost) for core, score in base()],
    )


def scattered(marks: int, clauses: int, seed: int) -> str:
    rng = random.Random(seed)
    pieces = []
    for _ in range(marks):
        pieces.append(rng.choice(LETTERS[:clauses]))
        pieces += ["xx"] * rng.choice((0, 0, 0, 1, 2, 9))
    return " ".join(pieces)


def test_14() -> list[Case]:
    four = Bool(should=tuple(t(w) for w in LETTERS[:4]))
    weighted = Bool(should=(t("aa", 1000), t("bb", 1)))
    values = [scattered(6, 4, i) for i in range(500)]
    return [
        cycling("one clause, count 1", 5000, 1, 50, 1),
        cycling("one clause, count 700", 5000, 1, 2, 700),
        cycling("one clause, count 2500", 5000, 1, 10**9, 2500),
        cycling("one clause, count 4999", 5000, 1, 50, 4999),
        cycling("one clause, count 5000", 5000, 1, 10**9, 5000),
        cycling("one clause, count 10**9", 5000, 1, 10**9, 10**9),
        cycling("one clause, nothing fits", 5000, 1, 1, 700),
        cycling("four clauses, room for three", 3000, 4, 8, 700),
        cycling("four clauses, the short core comes first", 3000, 4, 8, 1100),
        cycling("four clauses, any size", 3000, 4, 10**9, 2000),
        cycling("eight clauses, count 300", 2400, 8, 10**9, 300),
        cycling("eight clauses with boost 1000", 2400, 8, 23, 700, boost=1000),
        highlight_case("boosts 1 and 1000", FLAT, scattered(3000, 2, 5), weighted, 20, 500),
        highlight_case("scattered marks", FLAT, scattered(2000, 4, 6), four, 20, 500),
        highlight_case("scattered marks, count 10**9", FLAT, scattered(5000, 4, 7), four, 20, 10**9),
        highlight_case("500 values", FLAT, values, four, 20, 700),
        highlight_case("500 values, count 1", FLAT, values, four, 10**9, 1),
        cpu_case("cpu: 50 000 marks and count 20 000", "highlight"),
    ]


# -- processor time, without counting -----------------------------------------


def cpu_case(name: str, which: str) -> Case:
    def run() -> list[Problem]:
        result = run_timed(which)
        print(f"CPU {name}: {result}", flush=True)
        if "failure" in result:
            wanted = f"a right answer within {CPU_SECONDS} s of processor time and 1 GB of growth"
            return [Problem(name, wanted, result["failure"])]
        return []

    return Case(name, BUILTIN[0], BUILTIN[1], run)


def resident(pid: int) -> int | None:
    """The resident size of a process in bytes, or None where the system offers no way to ask."""
    try:
        with open(f"/proc/{pid}/statm") as statm:
            return int(statm.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    except (OSError, IndexError):
        pass
    if shutil.which("ps") is None:
        return None
    text = subprocess.run(["ps", "-o", "rss=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return int(text) * 1024 if text else None


def run_timed(which: str, script: str = "cpu.py") -> dict[str, Any]:
    """Run ``cpu.py`` in a child: it dies after CPU_SECONDS in the call, and is killed if it grows too much.

    The child prints ``ready`` just before the call and waits, so that its size can be taken first.
    """
    import quern

    here = Path(__file__).resolve().parent
    engine = Path(quern.__file__).resolve().parent.parent
    environment = dict(os.environ, PYTHONPATH=os.pathsep.join([str(engine), str(here)]))
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    with tempfile.TemporaryFile("w+") as errors:
        child = subprocess.Popen(
            [sys.executable, str(here / script), which],
            env=environment,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=errors,
            text=True,
        )
        assert child.stdin is not None and child.stdout is not None
        try:
            return watch(child, errors)
        finally:
            child.kill()
            child.wait()
            child.stdin.close()
            child.stdout.close()


def watch(child: subprocess.Popen[str], errors: IO[str]) -> dict[str, Any]:
    assert child.stdin is not None and child.stdout is not None
    deadline = time.monotonic() + 8 * CPU_SECONDS
    late = {"failure": "no answer in time"}
    if not select.select([child.stdout], [], [], 8 * CPU_SECONDS)[0]:
        return late
    grown = 0
    before: int | None = None
    if child.stdout.readline() == "ready\n":
        before = resident(child.pid)
        child.stdin.write("go\n")
        child.stdin.flush()
    while child.poll() is None:
        now = resident(child.pid)
        if before is not None and now is not None:
            grown = max(grown, now - before)
        if grown > MEMORY_GROWTH:
            return {"failure": "the process grew by more than 1 GB"}
        if time.monotonic() > deadline:
            return late
        time.sleep(0.05)
    if child.returncode == -signal.SIGPROF:
        return {"failure": f"more than {CPU_SECONDS} s of processor time in one call"}
    if child.returncode != 0:
        errors.seek(0)
        return {"failure": f"exit {child.returncode}: {errors.read()[-500:]}"}
    result: dict[str, Any] = json.loads(child.stdout.read().splitlines()[-1])
    # The child sees a peak that fell between two samples, if it is a new one.
    grown = max(grown, result.pop("new_peak", 0) - (before or 0)) if before is not None else grown
    result["grown_mb"] = round(grown / 1024**2, 1) if before is not None else "not measured"
    if grown > MEMORY_GROWTH:
        result["failure"] = "the process grew by more than 1 GB"
    return result
