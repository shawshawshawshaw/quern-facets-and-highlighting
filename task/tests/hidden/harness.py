"""Named cases, their basis in the contract, and running them against the engine and the model."""

from __future__ import annotations

import tempfile
import traceback
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import model
from quern import api
from quern.api import Config, Hit, Schema

FIXTURES = Path(__file__).resolve().parent / "fixtures"
PLAIN = Config()


@dataclass(frozen=True)
class Problem:
    note: str
    expected: Any
    actual: Any


@dataclass(frozen=True)
class Case:
    name: str
    section: int
    quote: str  # literal text of the contract
    run: Callable[[], list[Problem]]


@dataclass(frozen=True)
class Raised:
    name: str
    detail: str = ""

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Raised) and other.name == self.name

    __hash__ = None  # type: ignore[assignment]


def shorten(value: Any, limit: int = 600) -> str:
    text = repr(value)
    return text if len(text) <= limit else f"{text[:limit]}... ({len(text)} characters)"


def run_all(cases: Sequence[Case]) -> None:
    """Run every case, then report all failures at once."""
    names = [case.name for case in cases]
    assert len(set(names)) == len(names), "case names must be distinct"
    failures = []
    for case in cases:
        try:
            problems = case.run()
        except Exception as error:
            where = "".join(traceback.format_exception(error, limit=-3))
            problems = [Problem("unexpected exception", "a result", where)]
        for p in problems[:4]:
            failures.append(
                f"[{case.name}] (contract {case.section}) {p.note}\n"
                f"    expected: {shorten(p.expected)}\n    actual:   {shorten(p.actual)}"
            )
    failed = {line.split("]")[0] for line in failures}
    assert not failures, f"{len(failed)} of {len(cases)} cases failed\n" + "\n".join(failures)


def outcome(call: Callable[[], Any]) -> Any:
    try:
        return call()
    except Exception as error:
        return Raised(type(error).__name__, str(error))


def same(a: Any, b: Any) -> bool:
    """Equality, with a little room in scores: the contract fixes no order of float additions."""
    if isinstance(a, Hit) and isinstance(b, Hit):
        return a.key == b.key and abs(a.score - b.score) <= 2e-6
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b, strict=True))
    if isinstance(a, tuple) and isinstance(b, tuple):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b, strict=True))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    return type(a) is type(b) and a == b


# -- programs: the same operations on the engine and on the model -------------

Op = tuple[Any, ...]
Docs = Sequence[tuple[str, dict[str, Any]]]


def adds(docs: Docs) -> list[Op]:
    return [("add", key, fields) for key, fields in docs]


class Pair:
    """An engine index and a model that receive the same operations."""

    def __init__(self, schema: Schema, config: Config = PLAIN, fixture: str | None = None) -> None:
        import quern

        self.quern = quern
        self.schema = schema
        self.model = model.Model(schema)
        if fixture is None:
            self.index = quern.Index(schema, config)
        else:
            path = FIXTURES / f"{fixture}.idx"
            if not path.exists():
                raise FileNotFoundError(f"missing fixture {path.name}: run make_fixtures.py")
            self.index = quern.Index.load(str(path), config)
        self.pictures: dict[str, tuple[Any, model.Model]] = {}
        self.problems: list[Problem] = []

    def apply(self, ops: Sequence[Op]) -> Pair:
        for op in ops:
            kind, args = op[0], op[1:]
            if kind == "add":
                self.index.add(*args)
                self.model.add(*args)
            elif kind == "bad":
                for target, who in ((self.index, "engine"), (self.model, "model")):
                    got = outcome(lambda: target.add(*args))  # noqa: B023
                    if got != Raised("DocumentError"):
                        self.problems.append(Problem(f"{who}: add{args}", Raised("DocumentError"), got))
            elif kind == "delete":
                existed, wanted = self.index.delete(*args), self.model.delete(*args)
                if existed is not wanted:
                    self.problems.append(Problem(f"delete{args}", wanted, existed))
            elif kind == "flush":
                self.index.flush()
            elif kind == "merge":
                self.index.merge()
            elif kind == "reload":
                with tempfile.TemporaryDirectory() as folder:
                    path = str(Path(folder) / "saved")
                    self.index.save(path)
                    self.index = self.quern.Index.load(path, *args)
            else:
                assert kind == "open"
                self.pictures[args[0]] = (self.index.searcher(), self.model.searcher())
        return self

    def check(
        self,
        note: str,
        call: Callable[[Any, Callable[..., str]], Any],
        expected: Any = None,
        picture: str | None = None,
        view: Callable[[Any], Any] | None = None,
    ) -> None:
        """Compare engine, model and, if given, a value written by hand."""
        if picture is None:
            searcher, reference = self.index.searcher(), self.model.searcher()
        else:
            searcher, reference = self.pictures[picture]
        wanted = outcome(lambda: call(reference, model.render))
        got = outcome(lambda: call(searcher, self.quern.render))
        if expected is not None:
            if isinstance(expected, type):
                expected = Raised(expected.__name__)

            def seen(raw: Any) -> Any:
                return raw if view is None or isinstance(raw, Raised) else view(raw)

            if not same(seen(wanted), expected):
                self.problems.append(
                    Problem(f"{note}: MODEL differs from hand value", expected, seen(wanted))
                )
            if not same(seen(got), expected):
                self.problems.append(Problem(f"{note}: engine", expected, seen(got)))
                return
        if not same(got, wanted):
            self.problems.append(Problem(f"{note}: engine differs from model", wanted, got))


SEGMENTED = api.Config(buffer_docs=2, merge_factor=3)


def directed(
    name: str,
    basis: tuple[int, str],
    schema: Schema,
    docs: Docs,
    call: Callable[[Any, Callable[..., str]], Any],
    expected: Any,
    view: Callable[[Any], Any] | None = None,
) -> Case:
    """One call with a known answer, once from the buffer and once from segments."""

    def run() -> list[Problem]:
        problems: list[Problem] = []
        for layout, config, ops in (
            ("buffer", Config(), []),
            ("segments", SEGMENTED, [("flush",)]),
        ):
            pair = Pair(schema, config).apply([*adds(docs), *ops])
            pair.check(layout, call, expected, view=view)
            problems.extend(pair.problems)
        return problems

    return Case(name, basis[0], basis[1], run)
