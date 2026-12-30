import math

import pytest

from quern import Bool, Hit, Index, Keyword, Number, Phrase, Prefix, QueryError, Range, Schema, Term, Text


def norm(f: int, length: int, average: float) -> float:
    return 2.2 * f / (f + 1.2 * (0.25 + 0.75 * length / average))


def idf(documents: int, frequency: int) -> float:
    return math.log(1 + (documents - frequency + 0.5) / (frequency + 0.5))


def build() -> Index:
    index = Index(Schema({"body": Text(), "tag": Keyword(), "size": Number()}))
    index.add("a", {"body": "red fox red fox", "tag": "x", "size": 1})
    index.add("b", {"body": "red dog"})
    index.add("c", {"tag": ["x", "y", "x"]})
    return index


def test_term_scores_are_bm25_over_the_documents_that_have_the_field() -> None:
    # "c" has no body, so there are two documents with an average of three tokens.
    hits = build().searcher().search(Term("body", "red", boost=2))
    assert hits == [
        Hit("a", round(2 * idf(2, 2) * norm(2, 4, 3), 6)),
        Hit("b", round(2 * idf(2, 2) * norm(1, 2, 3), 6)),
    ]


def test_keyword_scores_count_values() -> None:
    hits = build().searcher().search(Term("tag", "x"))
    # The short "a" beats "c", which has the term twice among three values.
    assert hits == [
        Hit("a", round(idf(2, 2) * norm(1, 1, 2), 6)),
        Hit("c", round(idf(2, 2) * norm(2, 3, 2), 6)),
    ]


def test_phrase_and_bool_scores() -> None:
    searcher = build().searcher()
    phrase = (idf(2, 2) + idf(2, 1)) * norm(2, 4, 3)
    assert searcher.search(Phrase("body", "red fox")) == [Hit("a", round(phrase, 6))]
    query = Bool(
        must=(Phrase("body", "red fox"),),
        should=(Prefix("body", "fo", boost=3), Range("size", 0)),
        filter=(Term("tag", "x"),),
    )
    assert searcher.search(query) == [Hit("a", round(phrase + 3, 6))]


def test_equal_scores_keep_the_order_of_the_state_and_limit_cuts() -> None:
    searcher = build().searcher()
    assert searcher.search(Bool(), 2) == [Hit("a", 0.0), Hit("b", 0.0)]
    with pytest.raises(QueryError):
        searcher.search(Bool(), 0)


def test_deleted_documents_do_not_count() -> None:
    index = build()
    index.flush()
    index.delete("b")
    assert index.searcher().search(Term("body", "red")) == [Hit("a", round(idf(1, 1) * norm(2, 4, 4), 6))]
