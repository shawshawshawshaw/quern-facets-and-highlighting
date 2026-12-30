"""Test 15: random programs and documents, compared with the model.

Three tiers: many small programs (additions, deletions, merges, reloads, all methods); tiny documents
full of ties, against the model that enumerates every choice of cores; and documents with dozens of
marks where ``count`` cuts off among equal choices.

The seeds are ``1_000_000 * HIDDEN_SEED + i``; HIDDEN_SEED is 0 if the variable is not set. The first
mismatch of a run is reduced to a small reproduction.
"""

from __future__ import annotations

import os
import random
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from typing import Any

import model
from harness import Case, Op, Pair, Problem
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

BATCHES = 11  # named cases per tier
PROGRAMS = 100  # programs per batch
TINY = 150  # tiny documents per batch
DENSE = 40  # medium documents per batch
SHRINK_SECONDS = 8.0
WORDS = ["a", "ab", "abc", "b", "ba", "c", "the", "of", "A", "AB", "İs", "ß", "Straße", "ΟΔΟΣ", "x1"]
BETWEEN = [" ", " ", " ", ", ", "-", "_", " <&> ", "' ", " ̇ "]
TERMS = [w.lower() for w in WORDS] + ["zed", "a b", ""]
PARTS = ["a", "b", "ab", ""]
BASIS = (1, "Everything a searcher returns is determined by the schema, the state and the arguments")


def sentence(rng: random.Random) -> str:
    words = [rng.choice(WORDS[: rng.choice((4, 8, len(WORDS)))]) for _ in range(rng.randrange(7))]
    text = "".join(w + rng.choice(BETWEEN) for w in words)
    return text if rng.random() < 0.5 else text.strip()


def path(rng: random.Random) -> str:
    return "/".join(rng.choice(PARTS) for _ in range(rng.choice((1, 1, 2, 2, 3))))


def schema_of(rng: random.Random) -> Schema:
    gap = rng.choice((0, 1, 2, 100))
    stop = frozenset(w for w in ("the", "of", "c") if rng.random() < 0.5)
    pairs = [("a", ("b",)), ("ab", ("a", "zed")), ("b", ("ba", "c", "a b")), ("the", ("zed",))]
    synonyms = dict(p for p in pairs if rng.random() < 0.3)
    fields = {"t": Text(gap), "u": Text(gap), "k": Keyword(), "p": Keyword(), "n": Number(), "m": Number()}
    return Schema(fields, stop, synonyms)


def document(rng: random.Random) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    makers = {
        "t": sentence,
        "u": sentence,
        "k": lambda r: r.choice([*PARTS, "c"]),
        "p": path,
        "n": lambda r: r.randrange(-3, 13),
        "m": lambda r: r.randrange(4),
    }
    for name, make in makers.items():
        if rng.random() < 0.8:
            many = [make(rng) for _ in range(rng.choice((0, 1, 1, 2, 3)))]
            fields[name] = many[0] if len(many) == 1 and rng.random() < 0.5 else many
    return fields


def leaf(rng: random.Random) -> Query:
    kind = rng.choice(("term", "term", "prefix", "phrase", "near", "near", "range", "keyword"))
    field = rng.choice(("t", "t", "t", "u"))
    boost = rng.choice((1, 1, 1, 2, 5, 1000))
    word = rng.choice(TERMS[: rng.choice((6, len(TERMS)))])
    if kind == "term":
        return Term(field, word, boost)
    if kind == "prefix":
        return Prefix(field, word[: rng.randrange(3)], boost)
    if kind == "phrase":
        return Phrase(field, " ".join(rng.choice(WORDS[:8]) for _ in range(rng.randrange(1, 4))), boost)
    if kind == "near":
        words = tuple(
            rng.choice(("a", "b", "ab", "c", "a*", "*", "ab*", "zed", "ß"))
            for _ in range(rng.randrange(1, 5))
        )
        return Near(field, words, rng.choice((0, 1, 2, 3, 5, 8, 100, 10**9)), boost)
    if kind == "range":
        low = rng.choice((None, rng.randrange(-3, 10)))
        return Range("n", low, rng.choice((None, rng.randrange(-3, 12))))
    name = rng.choice(("k", "p"))
    return (Term if rng.random() < 0.6 else Prefix)(name, rng.choice(PARTS), boost)


def query_of(rng: random.Random, depth: int = 2) -> Query:
    if depth == 0 or rng.random() < 0.5:
        return leaf(rng)

    def some(limit: int, chance: float) -> tuple[Query, ...]:
        if rng.random() >= chance:
            return ()
        return tuple(query_of(rng, depth - 1) for _ in range(rng.randrange(1, limit)))

    return Bool(some(3, 0.4), some(4, 0.7), some(2, 0.2), some(2, 0.2))


def span(rng: random.Random) -> Span:
    return Span(rng.choice((None, rng.randrange(-4, 12))), rng.choice((None, rng.randrange(-4, 14))))


def request(rng: random.Random) -> Request:
    distinct = rng.choice((None, None, "k", "p"))
    limit = rng.choice((1, 2, 3, 10))
    least = rng.choice((1, 1, 1, 2, 3))
    kind = rng.randrange(3)
    if kind == 0:
        return Values(rng.choice(("k", "p")), limit, least, distinct)
    if kind == 1:
        under = rng.choice(("", "", "a", "b", "a/b", "a/", "/a", path(rng)))
        return Tree(rng.choice(("p", "p", "k")), under, limit, least, distinct)
    spans = [span(rng) for _ in range(rng.randrange(5))]
    if spans and rng.random() < 0.3:
        spans.append(spans[0])
    return Ranges(rng.choice(("n", "m")), tuple(spans), distinct)


def selections_of(rng: random.Random) -> dict[str, Selection]:
    result: dict[str, Selection] = {}
    for name in ("k", "p", "n", "m"):
        if rng.random() > 0.3:
            continue
        if name in ("n", "m"):
            result[name] = Within(tuple(span(rng) for _ in range(rng.randrange(1, 4))))
        elif rng.random() < 0.5:
            result[name] = AnyOf(tuple(rng.choice((*PARTS, "c", "a/b")) for _ in range(rng.randrange(4))))
        else:
            result[name] = Below(tuple(path(rng) for _ in range(rng.randrange(1, 4))))
    return result


# -- calls that can be written down, repeated and reduced ---------------------

Probe = tuple[Any, ...]  # method name, then its arguments


def call_of(probe: Probe) -> Callable[[Any, Callable[..., str]], Any]:
    kind, *args = probe
    if kind != "highlight":
        return lambda s, _: getattr(s, kind)(*args)

    def highlight(s: Any, render: Callable[..., str]) -> Any:
        found = s.highlight(*args)
        values = (s.get(args[1]) or {}).get(args[2], [])
        return found, [render(values[f.value], f) for f in found]

    return highlight


@dataclass
class Failure:
    schema: Schema
    config: Config
    ops: list[Op]
    probe: Probe
    picture: str | None = None
    tiny: bool = False  # compare with the model that enumerates every choice


def observe(f: Failure) -> tuple[str, Any, Any] | None:
    """What goes wrong, as (kind, expected, actual), or None."""
    try:
        pair = Pair(f.schema, f.config)
        if f.tiny:
            pair.model.chooser = model.choose_exhaustive
        pair.apply(f.ops)
    except Exception as error:
        return f"apply raises {type(error).__name__}", "no exception", repr(error)
    if pair.problems:
        p = pair.problems[0]
        return p.note, p.expected, p.actual
    if f.picture is not None and f.picture not in pair.pictures:
        return None
    pair.check("probe", call_of(f.probe), picture=f.picture)
    if not pair.problems:
        return None
    p = pair.problems[0]
    return "mismatch", p.expected, p.actual


def fewer_values(fields: dict[str, Any]) -> Iterator[dict[str, Any]]:
    for name, given in fields.items():
        rest = {k: v for k, v in fields.items() if k != name}
        yield rest
        if isinstance(given, list):
            for i in range(len(given)):
                yield {**fields, name: given[:i] + given[i + 1 :]}
        values = given if isinstance(given, list) else [given]
        for i, value in enumerate(values):
            if not isinstance(value, str):
                continue
            words = value.split(" ")
            for size in (len(words) // 2, len(words) // 4, 1):
                for start in range(0, len(words), max(size, 1)):
                    shorter = " ".join(words[:start] + words[start + max(size, 1) :])
                    if shorter != value:
                        yield {**fields, name: [*values[:i], shorter, *values[i + 1 :]]}


def smaller_queries(query: Query) -> Iterator[Query]:
    if not isinstance(query, Bool):
        return
    for name in ("must", "should", "must_not", "filter"):
        parts: tuple[Query, ...] = getattr(query, name)
        for i, part in enumerate(parts):
            yield part
            yield replace(query, **{name: parts[:i] + parts[i + 1 :]})
            for smaller in smaller_queries(part):
                yield replace(query, **{name: (*parts[:i], smaller, *parts[i + 1 :])})


def smaller_probes(probe: Probe) -> Iterator[Probe]:
    kind, *args = probe
    if kind in ("count", "search", "highlight", "facets"):
        for query in smaller_queries(args[0]):
            yield (kind, query, *args[1:])
    if kind == "highlight" and args[4] > 1:
        yield (kind, *args[:4], args[4] - 1)
    if kind == "facets":
        for at in (1, 2):
            for name in args[at]:
                yield (kind, *args[:at], {k: v for k, v in args[at].items() if k != name}, *args[at + 1 :])


def smaller(f: Failure) -> Iterator[Failure]:
    size = len(f.ops) // 2
    while size:
        for start in range(0, len(f.ops), size):
            yield replace(f, ops=f.ops[:start] + f.ops[start + size :])
        size //= 2
    for probe in smaller_probes(f.probe):
        yield replace(f, probe=probe)
    for i, op in enumerate(f.ops):
        if op[0] == "add":
            for fields in fewer_values(op[2]):
                yield replace(f, ops=[*f.ops[:i], ("add", op[1], fields), *f.ops[i + 1 :]])
    if f.config != Config():
        yield replace(f, config=Config())


def shrink(f: Failure) -> Failure:
    """Greedy reduction: keep any smaller input that fails in the same way, until time runs out."""
    seen = observe(f)
    if seen is None:
        return f
    deadline = time.monotonic() + SHRINK_SECONDS
    progress = True
    while progress and time.monotonic() < deadline:
        progress = False
        for candidate in smaller(f):
            if time.monotonic() > deadline:
                break
            other = observe(candidate)
            if other is not None and other[0] == seen[0]:
                f, progress = candidate, True
                break
    return f


reduced_one = False


def explain(seed: int, f: Failure) -> Problem:
    global reduced_one
    if not reduced_one:
        reduced_one = True
        f = shrink(f)
    kind, expected, actual = observe(f) or ("not reproducible on a second run", None, None)
    note = (
        f"HIDDEN_SEED={seed // 1_000_000} seed {seed}: {kind}\n"
        f"    schema = {f.schema}\n    config = {f.config}\n    ops = {f.ops}\n"
        f"    picture = {f.picture}\n    call = {f.probe}"
    )
    return Problem(note, expected, actual)


# -- tier 1: small programs ---------------------------------------------------


def probes(rng: random.Random) -> Iterator[Probe]:
    keys = [f"k{i}" for i in range(14)]
    query = query_of(rng)
    yield "count", query
    yield "search", query, rng.choice((1, 3, 30))
    yield "get", rng.choice(keys)
    requests = {f"r{i}": request(rng) for i in range(rng.randrange(1, 5))}
    selections = selections_of(rng)
    yield "facets", query if rng.random() < 0.4 else Bool(), requests, selections
    for _ in range(6):
        field = rng.choice(("t", "t", "u"))
        # Bool() next to a few leaves: every document matches and several clauses are active.
        wanted = Bool(must=(Bool(),), should=tuple(query_of(rng, 1) for _ in range(rng.randrange(1, 5))))
        chosen = query if rng.random() < 0.2 else wanted
        key, size = rng.choice(keys), rng.choice((1, 2, 3, 4, 6, 8, 12, 20, 40, 1000))
        yield "highlight", chosen, key, field, size, rng.choice((1, 2, 2, 3, 4, 6, 100))


def program(seed: int) -> Failure | None:
    rng = random.Random(seed)
    schema = schema_of(rng)

    def config() -> Config:
        return Config(rng.randrange(1, 6), rng.randrange(2, 5))

    first = config()
    pair = Pair(schema, first)
    ops: list[Op] = []

    def apply(op: Op) -> Failure | None:
        ops.append(op)
        try:
            pair.apply([op])
        except Exception:
            return Failure(schema, first, list(ops), ("count", Bool()))
        return Failure(schema, first, list(ops), ("count", Bool())) if pair.problems else None

    def ask(picture: str | None) -> Failure | None:
        for probe in probes(rng):
            pair.check("probe", call_of(probe), picture=picture)
            if pair.problems:
                return Failure(schema, first, list(ops), probe, picture)
        return None

    steps = rng.randrange(20, 45)
    opened = rng.randrange(steps)
    for step in range(steps):
        roll = rng.random()
        op: Op
        if roll < 0.66:
            op = ("add", f"k{rng.randrange(14)}", document(rng))
        elif roll < 0.82:
            op = ("delete", f"k{rng.randrange(14)}")
        elif roll < 0.89:
            op = ("flush",)
        elif roll < 0.94:
            op = ("merge",)
        else:
            op = ("reload", config())
        found = apply(op)
        if not found and step == opened:
            found = apply(("open", "early"))
        if not found and rng.random() < 0.15:
            found = ask(None)
        if found:
            return found
    return ask(None) or ask("early")


# -- tiers 2 and 3: documents full of ties ------------------------------------

LETTERS = ["aa", "bb", "cc", "dd"]
TIES = Schema({"t": Text(gap=1)})


def tied_values(rng: random.Random, words: list[str], values: int, repeats: tuple[int, int]) -> list[str]:
    """Repeated motifs of words of one length: many cores are equal in score and length."""
    result = []
    for _ in range(values):
        motif = [rng.choice(words + ["xx"] * rng.randrange(1, 4)) for _ in range(rng.randrange(2, 7))]
        tokens = motif * rng.randrange(*repeats)
        for _ in range(rng.choice((0, 0, 1, 3))):
            tokens[rng.randrange(len(tokens))] = rng.choice((*words, "xx", "aaaa"))
        wide = rng.choice((0.0, 0.0, 0.1))
        result.append("".join(x + ("  " if rng.random() < wide else " ") for x in tokens).strip())
    return result


def tied_query(rng: random.Random, words: list[str]) -> Query:
    boosts = rng.choice(((1,), (1,), (1, 1, 2), (1, 2, 3), (1, 1000)))
    leaves: list[Query] = [Term("t", w, rng.choice(boosts)) for w in words]
    extras: tuple[Query, ...] = (
        Phrase("t", f"{words[0]} {words[1]}", rng.choice(boosts)),
        Near("t", (words[0], words[1]), rng.choice((1, 2, 3)), rng.choice(boosts)),
        Prefix("t", words[0][:1], rng.choice(boosts)),
        Term("t", words[0], 2),
    )
    leaves += rng.sample(extras, rng.choice((0, 0, 1, 2)))
    if rng.random() < 0.25:
        leaves = leaves[-1:]
    return Bool(must=(Bool(),), should=tuple(leaves))


def tiny(seed: int) -> Failure | None:
    rng = random.Random(seed ^ 0x7171)
    words = LETTERS[: rng.randrange(2, 4)]
    values = tied_values(rng, words, rng.choice((1, 1, 2, 3)), (1, 3))
    kept = []
    room = 9
    for value in values:
        tokens = value.split()[: max(room, 0)]
        room -= len(tokens)
        kept.append(" ".join(tokens))
    ops: list[Op] = [("add", "d", {"t": kept})]
    pair = Pair(TIES).apply(ops)
    pair.model.chooser = model.choose_exhaustive
    for _ in range(4):
        query = tied_query(rng, words)
        probe = ("highlight", query, "d", "t", rng.choice((2, 5, 5, 8, 11, 100)), rng.randrange(1, 5))
        pair.check("probe", call_of(probe))
        if pair.problems:
            return Failure(TIES, Config(), ops, probe, tiny=True)
    return None


def dense(seed: int) -> Failure | None:
    rng = random.Random(seed ^ 0xD3D3)
    words = LETTERS[: rng.randrange(2, 5)]
    values = tied_values(rng, words, rng.choice((1, 1, 1, 2, 3)), (3, 10))
    ops: list[Op] = [("add", "d", {"t": values})]
    pair = Pair(TIES).apply(ops)
    for _ in range(3):
        query = tied_query(rng, words)
        size = rng.choice((2, 5, 5, 8, 8, 11, 14, 17, 23, 40))
        needed = len(pair.model.highlight(query, "d", "t", size, 10**6))
        count = rng.randrange(2, max(3, min(needed, 13)))
        probe = ("highlight", query, "d", "t", size, count)
        pair.check("probe", call_of(probe))
        if pair.problems:
            return Failure(TIES, Config(), ops, probe)
    return None


def batch(name: str, seeds: range, play: Callable[[int], Failure | None]) -> Case:
    def run() -> list[Problem]:
        for seed in seeds:
            try:
                found = play(seed)
            except Exception as error:
                return [Problem(f"HIDDEN_SEED={seed // 1_000_000} seed {seed}", "no exception", repr(error))]
            if found is not None:
                return [explain(seed, found)]
        return []

    return Case(f"{name}, seeds {seeds.start}..{seeds.stop - 1}", BASIS[0], BASIS[1], run)


def test_15() -> list[Case]:
    global reduced_one
    reduced_one = False
    offset = 1_000_000 * int(os.environ.get("HIDDEN_SEED", "0"))
    tiers = (
        ("programs", PROGRAMS, program),
        ("tiny documents", TINY, tiny),
        ("medium documents", DENSE, dense),
    )
    return [
        batch(name, range(offset + i * size, offset + (i + 1) * size), play)
        for i in range(BATCHES)
        for name, size, play in tiers
    ]
