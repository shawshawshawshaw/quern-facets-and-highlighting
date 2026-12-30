from pathlib import Path

import pytest

from quern import Bool, Near, Phrase, Prefix, QueryError, Range, Term
from quern.cli import main
from quern.parser import parse_query

EXAMPLES = Path(__file__).parent.parent / "examples"


def test_single_clauses() -> None:
    assert parse_query("tent", "body") == Term("body", "tent")
    assert parse_query("brand:Northwind^3", "body") == Term("brand", "Northwind", 3)
    assert parse_query("po*", "body") == Prefix("body", "po")
    assert parse_query('title:"a solo tent"^2', "body") == Phrase("title", "a solo tent", 2)
    assert parse_query("near/5(tent po*)", "body") == Near("body", ("tent", "po*"), 5)
    assert parse_query("price:[10 TO 20]", "body") == Range("price", 10, 20)
    assert parse_query("price:[ * TO -3 ]", "body") == Range("price", None, -3)


def test_modifiers_and_groups() -> None:
    a, b, c, d = (Term("body", text) for text in "abcd")
    assert parse_query("+a -b #c d", "body") == Bool(must=(a,), should=(d,), must_not=(b,), filter=(c,))
    assert parse_query("-a", "body") == Bool(must_not=(a,))
    inner = Bool(should=(Term("body", "x"), Term("body", "y-z")))
    assert parse_query("+(x (y-z))", "body") == Bool(must=(inner,))


def test_syntax_errors() -> None:
    bad = ["", "()", "(a", "a)", '"a', "+ a", "a(b)", "title:(a)", "price:[1 TO]", "near/x(a b)", "a^0", "a^"]
    for text in [*bad, "(" * 60 + "a" + ")" * 60]:
        with pytest.raises(QueryError):
            parse_query(text, "body")


def test_the_command_line(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = str(tmp_path / "index")
    assert main(["build", path, str(EXAMPLES / "schema.json"), str(EXAMPLES / "docs.jsonl")]) == 0
    assert capsys.readouterr().out == "indexed 12 documents\n"
    assert main(["count", path, "brand:Northwind"]) == 0
    assert capsys.readouterr().out == "4\n"
    assert main(["search", path, '"head torch"', "--field", "title", "--limit", "1"]) == 0
    assert capsys.readouterr().out.endswith("\tbeam-200\n")
    assert main(["show", path, "ember-pot"]) == 0
    assert '"Kestrel"' in capsys.readouterr().out
    assert main(["show", path, "nothing"]) == 1
    assert main(["count", path, "colour:red"]) == 2
    assert "unknown field" in capsys.readouterr().err
