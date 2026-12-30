import json
from pathlib import Path

import pytest

from quern import Bool, Config, FormatError, Index, Keyword, Number, Phrase, Schema, Term, Text

SAVED = Path(__file__).parent / "data" / "saved_v1.json"


def test_a_loaded_index_answers_like_the_saved_one(tmp_path: Path) -> None:
    schema = Schema(
        {"body": Text(gap=3), "tag": Keyword(), "size": Number()},
        stopwords=frozenset({"the"}),
        synonyms={"tv": ("television",)},
    )
    index = Index(schema, Config(buffer_docs=2))
    index.add("a", {"body": ["the tv", "on the wall"], "size": [1, 1]})
    index.add("b", {"body": "television \ud800\udc00", "tag": "\ud800\udc00"})
    index.add("c", {})
    index.delete("c")
    index.add("d", {})
    path = str(tmp_path / "index.json")
    index.save(path)
    loaded = Index.load(path, Config(buffer_docs=1))
    for query in (Bool(), Term("body", "television"), Term("tag", "\ud800\udc00"), Phrase("body", "tv on")):
        assert loaded.searcher().search(query) == index.searcher().search(query)
    for key in "abcd":
        assert loaded.searcher().get(key) == index.searcher().get(key)
    assert [entry.name for entry in tmp_path.iterdir()] == ["index.json"]


def test_a_file_of_version_1_is_read() -> None:
    searcher = Index.load(str(SAVED)).searcher()
    assert [hit.key for hit in searcher.search(Term("body", "shelter"))] == ["tent"]
    assert searcher.count(Bool()) == 3
    assert searcher.get("stove") == {"body": ["A small stove."], "brand": ["Kestrel"], "price": [45, 39]}


def test_other_files_are_refused(tmp_path: Path) -> None:
    mark = b'{"format": "quern-index", "version": 1, '
    contents = [
        b"",
        b"\xff\xfe",
        b"[1, 2]",
        b'{"format": "other", "version": 1}',
        b'{"format": "quern-index", "version": 2, "schema": {"fields": {}}, "documents": []}',
        mark + b'"documents": []}',
        mark + b'"schema": {"fields": {}}}',
        mark + b'"schema": {"fields": {"a": {"type": []}}}, "documents": []}',
        mark + b'"schema": {"fields": {}}, "documents": [{"key": "a"}]}',
    ]
    path = tmp_path / "file"
    for content in contents:
        path.write_bytes(content)
        with pytest.raises(FormatError):
            Index.load(str(path))


def test_a_document_that_does_not_fit_is_a_format_error(tmp_path: Path) -> None:
    data = json.loads(SAVED.read_text(encoding="utf-8"))
    data["documents"][0]["fields"]["price"] = ["cheap"]
    path = tmp_path / "file"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(FormatError):
        Index.load(str(path))


def test_a_missing_file_is_an_os_error(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        Index.load(str(tmp_path / "nothing"))
