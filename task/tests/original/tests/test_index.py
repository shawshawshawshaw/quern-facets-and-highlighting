import pytest

from quern import Bool, Config, DocumentError, Index, Keyword, Number, Schema, Term, Text

SCHEMA = Schema({"body": Text(), "tag": Keyword(), "size": Number()})


def test_get_returns_new_lists() -> None:
    index = Index(SCHEMA)
    values = ["one", "one"]
    index.add("a", {"body": values, "size": 3, "tag": []})
    values.append("two")
    first = index.searcher().get("a")
    assert first == {"body": ["one", "one"], "size": [3]}
    assert first is not None
    first["body"].clear()
    assert index.searcher().get("a") == {"body": ["one", "one"], "size": [3]}
    assert index.searcher().get("b") is None


def test_a_bad_document_changes_nothing() -> None:
    index = Index(SCHEMA)
    index.add("a", {"body": "kept"})
    bad: list[dict[str, object]] = [
        {"colour": "red"},
        {"body": 1},
        {"tag": ["x", 2]},
        {"size": True},
        {"size": "3"},
        {"body": None},
    ]
    for fields in bad:
        with pytest.raises(DocumentError):
            index.add("a", fields)  # type: ignore[arg-type]
    assert index.searcher().get("a") == {"body": ["kept"]}


def test_replacing_moves_a_document_to_the_end() -> None:
    index = Index(SCHEMA, Config(buffer_docs=2))
    for key in "abc":
        index.add(key, {"tag": "x"})
    index.add("a", {"tag": "x"})
    assert [hit.key for hit in index.searcher().search(Term("tag", "x"))] == ["b", "c", "a"]
    assert index.delete("b") is True
    assert index.delete("b") is False
    assert [hit.key for hit in index.searcher().search(Bool())] == ["c", "a"]


def test_a_searcher_does_not_see_later_changes() -> None:
    index = Index(SCHEMA, Config(buffer_docs=2))
    for key in "abc":
        index.add(key, {"body": "word"})
    searcher = index.searcher()
    index.delete("a")
    index.add("b", {"body": "other"})
    index.add("d", {"body": "word"})
    index.merge()
    assert [hit.key for hit in searcher.search(Term("body", "word"))] == ["a", "b", "c"]
    assert searcher.get("b") == {"body": ["word"]}


def test_segments_are_flushed_and_merged_without_changing_results() -> None:
    small = Index(SCHEMA, Config(buffer_docs=1, merge_factor=3))
    large = Index(SCHEMA, Config(buffer_docs=1000))
    for number in range(40):
        for index in (small, large):
            index.add(f"d{number % 25}", {"body": f"common w{number % 7}", "size": number})
    assert 1 <= small.segment_count() <= 3
    assert large.segment_count() == 0
    query = Bool(should=(Term("body", "common"), Term("body", "w3")))
    assert small.searcher().search(query, 100) == large.searcher().search(query, 100)
    small.merge()
    assert small.segment_count() == 1
    assert small.searcher().search(query, 100) == large.searcher().search(query, 100)
    large.flush()
    assert large.segment_count() == 1


def test_merging_nothing_leaves_no_segment() -> None:
    index = Index(SCHEMA, Config(buffer_docs=1))
    index.add("a", {})
    assert index.searcher().get("a") == {}
    index.delete("a")
    index.merge()
    assert index.segment_count() == 0
    assert index.searcher().count(Bool()) == 0
