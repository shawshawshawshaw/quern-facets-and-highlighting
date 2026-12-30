from quern import Keyword, Schema, Text
from quern.analysis import Token, phrase_words, tokenize
from quern.documents import analyze


def test_tokens_keep_the_offsets_of_the_given_text() -> None:
    assert tokenize("Tent-poles, 2x!") == [Token(0, 4, "tent"), Token(5, 10, "poles"), Token(12, 14, "2x")]
    assert tokenize("snake_case") == [Token(0, 5, "snake"), Token(6, 10, "case")]
    # Lowering the capital dotted I gives two characters; the offsets are those of the original.
    assert tokenize("\u0130x y") == [Token(0, 2, "i\u0307x"), Token(3, 4, "y")]


def test_phrase_words_keep_their_places() -> None:
    assert phrase_words("State of the Art", {"of", "the"}) == [(0, "state"), (3, "art")]
    assert phrase_words("the of", {"of", "the"}) == []


def test_positions_stopwords_synonyms_and_gaps() -> None:
    schema = Schema(
        {"body": Text(gap=5)}, stopwords=frozenset({"the"}), synonyms={"tv": ("Television", "tv")}
    )
    analyzed = analyze(schema, "d", {"body": ["the TV", "...", "tv the"]})
    assert analyzed.terms["body"] == {"tv": (1, 7), "Television": (1, 7)}
    assert analyzed.document.lengths["body"] == 4


def test_keyword_values_are_terms_as_they_are() -> None:
    analyzed = analyze(Schema({"tag": Keyword()}), "d", {"tag": ["New", "", "New"]})
    assert analyzed.terms["tag"] == {"New": (0, 2), "": (1,)}
    assert analyzed.document.lengths["tag"] == 3
