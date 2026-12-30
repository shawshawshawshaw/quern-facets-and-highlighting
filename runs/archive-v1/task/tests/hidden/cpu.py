"""One large call, timed with ``time.process_time`` and nothing counted. Run by ``work_cases.py``."""

from __future__ import annotations

import json
import random
import resource
import signal
import sys
import time
from collections.abc import Callable
from typing import Any

import oracle
from limits import CPU_SECONDS
from model import Core
from quern.api import Bool, Fragment, Number, Query, Ranges, Schema, Span, Term, Text
from work_cases import periodic

Call = tuple[Callable[[], Any], Callable[[Any], bool]]
MARKS, COUNT, SIZE = 50_000, 20_000, 10**9


def span_data() -> tuple[list[dict[str, Any]], tuple[Span, ...]]:
    rng = random.Random(4)
    docs = [{"n": [rng.randrange(1000) for _ in range(4)]} for _ in range(50_000)]
    spans = tuple(Span(rng.randrange(150), rng.randrange(850, 1001)) for _ in range(30_000))
    return docs, spans


def facets() -> Call:
    import quern

    docs, spans = span_data()
    requests = {"r": Ranges("n", spans)}
    expected = oracle.facets(docs, requests, {})
    index = quern.Index(Schema({"n": Number()}))
    for i, doc in enumerate(docs):
        index.add(f"k{i}", doc)
    index.flush()
    searcher = index.searcher()
    return lambda: searcher.facets(Bool(), requests), lambda got: got == expected


def mark_data() -> tuple[str, Query, list[tuple[Core, int]]]:
    text = " ".join(("aa", "bb")[i % 2] for i in range(MARKS))
    query = Bool(should=(Term("t", "aa"), Term("t", "bb")))
    return text, query, periodic(MARKS, 2, SIZE, COUNT)()


def highlight() -> Call:
    import quern

    text, query, cores = mark_data()
    schema = Schema({"t": Text()})
    truth = oracle.Highlighting(schema, {"t": [text]}, query, "t")
    expected: list[Fragment] = oracle.fragments(truth.tokens, truth.marked, cores, SIZE)
    index = quern.Index(schema)
    index.add("d", {"t": text})
    index.flush()
    searcher = index.searcher()
    return lambda: searcher.highlight(query, "d", "t", SIZE, COUNT), lambda got: got == expected


def peak() -> int:
    """The largest resident size so far, in bytes."""
    unit = 1 if sys.platform == "darwin" else 1024
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * unit


def timed(call: Callable[[], Any], right: Callable[[Any], bool]) -> None:
    """Print the processor time of ``call``; the process dies if it takes more than CPU_SECONDS."""
    print("ready", flush=True)
    sys.stdin.readline()  # the parent takes the size of this process now
    old_peak = peak()
    signal.signal(signal.SIGPROF, signal.SIG_DFL)  # the kernel ends the process, even inside a builtin
    signal.setitimer(signal.ITIMER_PROF, CPU_SECONDS)
    before = time.process_time()
    got = call()
    used = time.process_time() - before
    signal.setitimer(signal.ITIMER_PROF, 0)
    result: dict[str, Any] = {"seconds": round(used, 2)}
    if peak() > old_peak:
        result["new_peak"] = peak()
    if not right(got):
        result["failure"] = "wrong answer"
    print(json.dumps(result))


if __name__ == "__main__":
    timed(*{"facets": facets, "highlight": highlight}[sys.argv[1]]())
