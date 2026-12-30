import pytest

from quern import (
    Bool,
    Index,
    Keyword,
    Near,
    Number,
    Phrase,
    Prefix,
    Query,
    QueryError,
    Range,
    Schema,
    Searcher,
    Term,
    Text,
)


@pytest.fixture
def searcher() -> Searcher:
    schema = Schema({"body": Text(gap=2), "tag": Keyword(), "size": Number()}, stopwords=frozenset({"of"}))
    index = Index(schema)
    index.add("art", {"body": "state of the art", "tag": "Ab", "size": [1, 9]})
    index.add("split", {"body": ["the state", "art now"], "size": 5})
    index.add("tent", {"body": "tent pole tent", "tag": ["abc", ""]})
    return index.searcher()


def keys(searcher: Searcher, query: Query) -> set[str]:
    return {hit.key for hit in searcher.search(query, 10)}


def test_term_and_prefix_take_the_text_as_it_is(searcher: Searcher) -> None:
    assert keys(searcher, Term("body", "Tent")) == set()
    assert keys(searcher, Term("tag", "Ab")) == {"art"}
    assert keys(searcher, Term("tag", "")) == {"tent"}
    assert keys(searcher, Prefix("tag", "ab")) == {"tent"}
    assert keys(searcher, Prefix("body", "")) == {"art", "split", "tent"}


def test_phrase_keeps_the_places_of_stopwords(searcher: Searcher) -> None:
    assert keys(searcher, Phrase("body", "state of the art")) == {"art"}
    assert keys(searcher, Phrase("body", "of art")) == {"art", "split"}
    assert keys(searcher, Phrase("body", "of")) == set()
    assert keys(searcher, Phrase("body", "state art")) == set()


def test_phrase_and_near_count_the_gap_between_values(searcher: Searcher) -> None:
    # "the state" ends at position 1, so "art" is at position 4 after a gap of 2.
    assert keys(searcher, Near("body", ("state", "art"), 2)) == set()
    assert keys(searcher, Near("body", ("art", "state"), 3)) == {"art", "split"}


def test_near_needs_a_position_for_every_word(searcher: Searcher) -> None:
    assert keys(searcher, Near("body", ("tent", "tent"), 2)) == {"tent"}
    assert keys(searcher, Near("body", ("tent", "tent"), 1)) == set()
    assert keys(searcher, Near("body", ("t*", "tent", "pole"), 2)) == {"tent"}
    assert keys(searcher, Near("body", ("t*", "tent", "tent"), 9)) == set()
    assert keys(searcher, Near("body", ("p*",), 0)) == {"tent"}


def test_range_and_bool(searcher: Searcher) -> None:
    assert keys(searcher, Range("size", 2, 8)) == {"split"}
    assert keys(searcher, Range("size", 9)) == {"art"}
    assert keys(searcher, Range("size")) == {"art", "split"}
    assert keys(searcher, Bool()) == {"art", "split", "tent"}
    assert keys(searcher, Bool(must_not=(Range("size"),))) == {"tent"}
    either = (Term("body", "tent"), Term("body", "now"))
    assert keys(searcher, Bool(should=either)) == {"split", "tent"}
    assert keys(searcher, Bool(filter=(Range("size"),), should=either)) == {"art", "split"}
    assert searcher.count(Bool(must=(Term("body", "art"),), must_not=(Term("body", "now"),))) == 1


def test_bad_queries_are_refused(searcher: Searcher) -> None:
    queries: list[Query] = [
        Term("nope", "x"),
        Term("size", "1"),
        Phrase("tag", "x"),
        Range("body"),
        Near("body", (), 1),
        Near("body", ("a",) * 9, 1),
        Near("body", ("a",), -1),
        Bool(must=(Term("body", "absent"), Bool(must_not=(Prefix("size", ""),)))),
    ]
    for query in queries:
        with pytest.raises(QueryError):
            searcher.count(query)
        with pytest.raises(QueryError):
            searcher.search(query)
