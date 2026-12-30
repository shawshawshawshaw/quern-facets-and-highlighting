import random
from collections.abc import Iterator, Sequence
from itertools import permutations
from pathlib import Path

import pytest

from quern import (
    Bool,
    Fragment,
    Index,
    Keyword,
    Near,
    Number,
    Phrase,
    Prefix,
    Query,
    QueryError,
    Schema,
    Term,
    Text,
    render,
)

SCHEMA = Schema(
    {"body": Text(gap=3), "title": Text(), "tag": Keyword(), "size": Number()},
    stopwords=frozenset({"the", "of"}),
    synonyms={"tv": ("television",)},
)
SAVED = Path(__file__).parent / "data" / "saved_v1.json"

Shown = list[tuple[int, str, int]]


def term(text: str, boost: int = 1) -> Term:
    return Term("body", text, boost)


def near(words: str, distance: int) -> Near:
    return Near("body", tuple(words.split()), distance)


def anyof(*words: str) -> Bool:
    return Bool(should=tuple(map(term, words)))


def highlight(body: str | list[str], query: Query, size: int = 100, count: int = 1) -> list[Fragment]:
    index = Index(SCHEMA)
    index.add("d", {"body": body, "title": "x", "tag": "x", "size": 1})
    return index.searcher().highlight(query, "d", "body", size, count)


def shown(body: str | list[str], query: Query, size: int = 100, count: int = 1) -> Shown:
    """The fragments as (value, text with brackets around the marks, score)."""
    values = [body] if isinstance(body, str) else body
    return [
        (f.value, render(values[f.value], f, "[", "]"), f.score) for f in highlight(body, query, size, count)
    ]


def test_the_example_of_the_readme() -> None:
    value = "The kettle boils fast. A quiet kettle, too."
    [fragment] = highlight(value, term("kettle"), 20)
    assert fragment == Fragment(0, 0, 16, ((4, 10),), 1)
    assert render(value, fragment) == "The <em>kettle</em> boils"


def test_render_escapes_the_text_but_not_the_tags() -> None:
    value = """x <b> & "c" 'd' y"""
    fragment = Fragment(0, 2, 15, ((3, 4), (9, 10)), 1)
    assert render(value, fragment) == "&lt;<em>b</em>&gt; &amp; &quot;<em>c</em>&quot; &#x27;d&#x27;"
    assert render("a & b", Fragment(0, 0, 5, ((4, 5),), 1), "<i a='&'>", "</i>") == "a &amp; <i a='&'>b</i>"


def test_offsets_refer_to_the_value_as_given() -> None:
    # Lowering the first word makes it longer.
    value = "İİ TV, Télé"
    assert highlight(value, term("television"))[0].marks == ((3, 5),)
    assert shown(value, Prefix("body", "tél")) == [(0, "İİ TV, [Télé]", 1)]
    assert shown(value, Prefix("body", "tele")) == [(0, "İİ [TV], Télé", 1)]
    assert shown(value, term("TV")) == []


def test_only_the_active_parts_of_a_query_mark() -> None:
    query = Bool(
        must=(term("x"), Term("title", "x")),
        should=(Bool(must=(term("y"), term("absent"))), term("w")),
        filter=(term("z"),),
        must_not=(term("absent"),),
    )
    assert shown("x y z w", query) == [(0, "[x] y z [w]", 2)]
    nested = Bool(should=(Bool(must=(term("y"),), filter=(term("z"),)), term("w")))
    assert shown("x y z w", nested) == [(0, "x [y] z [w]", 2)]
    assert shown("x y z w", Bool(filter=(term("x"),))) == []
    assert shown("x y z w", Term("title", "x")) == []
    assert shown("x y z w", Bool(must=(term("x"), term("absent")))) == []
    assert shown("x y z w", Bool(should=(term("x"),), must_not=(term("y"),))) == []


def test_equal_queries_are_one_clause() -> None:
    value = "a a a q q q q q b c"
    repeated = Bool(should=(term("a"), term("a"), Bool(must=(term("a"),)), term("b"), term("c")))
    assert shown(value, repeated, size=5) == [(0, "[b] [c]", 2)]
    assert shown("a", Bool(should=(term("a"), term("a", boost=2)))) == [(0, "[a]", 3)]


def test_phrase_marks_its_words_but_no_stopwords() -> None:
    value = "the state of the art, a state"
    assert shown(value, Phrase("body", "state of the art")) == [(0, "the [state] of the [art], a state", 1)]
    assert shown(value, Phrase("body", "the of")) == []
    assert shown("a b a b a", Phrase("body", "a b")) == [(0, "[a] [b] [a] [b] a", 1)]


@pytest.mark.parametrize(
    ("value", "query", "expected"),
    [
        # Every position of every witness is marked.
        ("cat dog cat dog cat", near("cat dog", 1), "[cat] [dog] [cat] [dog] [cat]"),
        ("cat cat dog", near("cat dog", 2), "[cat] [cat] [dog]"),
        ("cat dog q q q cat", near("cat dog", 1), "[cat] [dog] q q q cat"),
        # The last "quick" could serve either word, but not both.
        ("quick queen aa bb quick cc", near("quick qu*", 1), "[quick] [queen] aa bb quick cc"),
        ("dog dog cat dog", near("dog dog", 1), "[dog] [dog] cat dog"),
        ("ab abc q abc", near("ab* abc", 1), "[ab] [abc] q abc"),
    ],
)
def test_near_marks(value: str, query: Near, expected: str) -> None:
    assert shown(value, query) == [(0, expected, 1)]


def test_near_needs_different_positions() -> None:
    assert shown("dog cat dog", near("dog dog", 1)) == []
    assert shown("tv", near("tv television", 5)) == []


def test_positions_of_later_values_leave_the_gap() -> None:
    values = ["q cat", "dog cat dog"]
    assert shown(values, near("cat dog", 1)) == [(1, "[dog] [cat] [dog]", 1)]
    assert shown(values, near("cat dog", 3)) == [(1, "[dog] [cat] [dog]", 1)]
    assert shown(values, near("cat dog", 4), count=2) == [(0, "q [cat]", 1), (1, "[dog] [cat] [dog]", 1)]
    # A value without tokens takes no room.
    spread = ["cat", "--", "dog"]
    assert shown(spread, near("cat dog", 4), count=3) == [(0, "[cat]", 1), (2, "[dog]", 1)]
    assert shown(spread, near("cat dog", 3)) == []


def test_the_score_comes_first_even_against_the_best_single_core() -> None:
    query = anyof("a", "b", "c", "d")
    # "b c" alone scores as much per core and is shorter, but leaves less for the second one.
    assert shown("a q b c q d", query, size=5, count=2) == [(0, "[a] q [b]", 2), (0, "[c] q [d]", 2)]


def test_then_the_fewest_cores() -> None:
    assert shown("a q b", anyof("a", "b"), size=10, count=3) == [(0, "[a] q [b]", 2)]


def test_then_the_smallest_length() -> None:
    value = "a ooo b zzzz zzzz a b zzzz"
    assert shown(value, anyof("a", "b"), size=7) == [(0, "[a] [b]", 2)]
    assert highlight(value, anyof("a", "b"), size=7)[0].start == 18


def test_then_the_earliest() -> None:
    assert shown("a b zzzzzzzz b a", anyof("a", "b"), size=3) == [(0, "[a] [b]", 2)]
    assert shown("a zzzz A zzzz a", term("a"), size=1, count=2) == [(0, "[a]", 1), (0, "[A]", 1)]
    assert shown(["b a", "a b"], anyof("a", "b"), size=3) == [(0, "[b] [a]", 2)]


def test_fragments_come_in_the_order_of_the_text() -> None:
    query = Bool(should=(term("b"), term("a", boost=5)))
    assert shown("b zzzzzzzz a", query, size=1, count=9) == [(0, "[b]", 1), (0, "[a]", 5)]
    assert shown("b zzzzzzzz a", query, size=1) == [(0, "[a]", 5)]


def test_a_core_fits_into_the_size() -> None:
    assert shown("abcdefgh ab", Prefix("body", "ab"), size=3, count=2) == [(0, "[ab]", 1)]
    assert shown("abcdefgh ab", Prefix("body", "ab"), size=1) == []
    assert shown(["a", "b"], anyof("a", "b"), count=2) == [(0, "[a]", 1), (1, "[b]", 1)]


@pytest.mark.parametrize(
    ("word", "expected"),
    [("dd", "cc [dd] ee"), ("aa", "[aa] bb cc"), ("gg", "ff [gg]")],
)
def test_a_core_is_filled_up_with_whole_tokens_on_both_sides(word: str, expected: str) -> None:
    assert shown("aa bb cc dd ee ff gg", term(word), size=8) == [(0, expected, 1)]


def test_a_fragment_marks_all_marked_tokens_in_it() -> None:
    assert shown("kettle pot kettle", term("kettle"), size=20) == [(0, "[kettle] pot [kettle]", 1)]


def test_fragments_do_not_overlap() -> None:
    assert shown("a qq qq qq b", anyof("a", "b"), size=10, count=2) == [
        (0, "[a] qq qq qq", 1),
        (0, "[b]", 1),
    ]
    query = Bool(should=(term("a"), term("b", 5), term("c", 5)))
    assert shown("a q b c", query, size=5, count=2) == [(0, "[a] q", 1), (0, "[b] [c]", 10)]


def test_nothing_to_show_and_bad_arguments() -> None:
    index = Index(SCHEMA)
    index.add("d", {"body": "a", "tag": "a"})
    searcher = index.searcher()
    assert searcher.highlight(term("a"), "nope", "body") == []
    assert searcher.highlight(term("b"), "d", "body") == []
    assert searcher.highlight(term("a"), "d", "title") == []
    bad: list[tuple[Query, str, int, int]] = [
        (term("a"), "nope", 1, 1),
        (term("a"), "tag", 1, 1),
        (term("a"), "size", 1, 1),
        (term("a"), "body", 0, 1),
        (term("a"), "body", 1, 0),
        (Term("nope", "a"), "body", 1, 1),
        (Bool(must_not=(near("a", -1),)), "body", 1, 1),
    ]
    for query, field, size, count in bad:
        for key in ("d", "nope"):
            with pytest.raises(QueryError):
                searcher.highlight(query, key, field, size, count)


def test_a_searcher_keeps_its_highlights() -> None:
    index = Index(SCHEMA)
    index.add("d", {"body": "a b"})
    index.add("e", {"body": "a"})
    index.flush()
    opened = index.searcher()
    index.delete("d")
    index.add("e", {"body": "c"})
    assert opened.highlight(term("b"), "d", "body") == [Fragment(0, 0, 3, ((2, 3),), 1)]
    assert opened.highlight(term("a"), "e", "body") == [Fragment(0, 0, 1, ((0, 1),), 1)]
    assert index.searcher().highlight(term("b"), "d", "body") == []


def test_a_file_of_version_1_has_highlights() -> None:
    searcher = Index.load(str(SAVED)).searcher()
    fragments = searcher.highlight(Term("body", "shelter"), "tent", "body")
    assert fragments == [Fragment(0, 0, 12, ((8, 12),), 1)]


# -- random documents against the wording of the contract, tried out exhaustively ----------------

Token = tuple[int, int, int, str]  # value, start, end, word
Run = tuple[int, int, int, int]  # value, start, end, score


def tokens_of(values: Sequence[str]) -> list[Token]:
    found = []
    for value, text in enumerate(values):
        start = 0
        for word in text.split(" "):
            found.append((value, start, start + len(word), word))
            start += len(word) + 1
    return found


def choices(runs: list[Run], after: tuple[int, int], left: int) -> Iterator[list[Run]]:
    yield []
    for run in runs if left else []:
        if (run[0], run[1]) >= after:
            for rest in choices(runs, (run[0], run[2] + 1), left - 1):
                yield [run, *rest]


def expected_fragments(
    values: Sequence[str], clauses: set[tuple[str, int]], size: int, count: int
) -> list[Fragment]:
    tokens = tokens_of(values)
    runs = []
    for first, (value, start, _, _) in enumerate(tokens):
        for last in range(first, len(tokens)):
            if tokens[last][0] != value or tokens[last][2] - start > size:
                break
            words = {token[3] for token in tokens[first : last + 1]}
            if score := sum(boost for word, boost in clauses if word in words):
                runs.append((value, start, tokens[last][2], score))
    cores = min(
        choices(runs, (0, 0), count),
        key=lambda c: (-sum(r[3] for r in c), len(c), sum(r[2] - r[1] for r in c), [r[:3] for r in c]),
    )
    marked = {word for word, _ in clauses}
    found: list[Fragment] = []
    for place, (value, start, end, score) in enumerate(cores):
        reach = start - (size - (end - start)) // 2
        if found and found[-1].value == value:
            reach = max(reach, found[-1].end)
        start = min(t[1] for t in tokens if t[0] == value and t[1] >= reach)
        limit = start + size
        if place + 1 < len(cores) and cores[place + 1][0] == value:
            limit = min(limit, cores[place + 1][1])
        end = max(t[2] for t in tokens if t[0] == value and t[2] <= limit)
        marks = tuple((t[1], t[2]) for t in tokens if t[0] == value and t[1] >= start and t[2] <= end)
        marks = tuple((a, b) for a, b in marks if values[value][a:b] in marked)
        found.append(Fragment(value, start, end, marks, score))
    return found


def test_cores_and_fragments_of_random_documents() -> None:
    random_ = random.Random(7)
    for _ in range(250):
        values = [
            " ".join(random_.choices(["a", "bb", "c", "q", "qqqq"], k=random_.randint(1, 6)))
            for _ in range(random_.randint(1, 2))
        ]
        clauses = [(random_.choice(["a", "bb", "c"]), random_.randint(1, 3)) for _ in range(3)]
        size, count = random_.randint(1, 12), random_.randint(1, 4)
        query = Bool(should=tuple(term(word, boost) for word, boost in clauses))
        expected = expected_fragments(values, set(clauses), size, count)
        assert highlight(values, query, size, count) == expected, (values, clauses, size, count)


def test_near_marks_of_random_documents() -> None:
    random_ = random.Random(11)
    for _ in range(250):
        tokens = random_.choices(["a", "ab", "b", "q"], k=random_.randint(1, 8))
        words = random_.choices(["a", "ab", "b", "a*"], k=random_.randint(1, 3))
        distance = random_.randint(0, 5)
        expected: set[int] = set()
        for places in permutations(range(len(tokens)), len(words)):
            if max(places) - min(places) <= distance and all(
                tokens[p].startswith(w[:-1]) if w.endswith("*") else tokens[p] == w
                for p, w in zip(places, words, strict=True)
            ):
                expected.update(places)
        value = " ".join(tokens)
        starts = [start for _, start, _, _ in tokens_of([value])]
        fragments = highlight(value, near(" ".join(words), distance), count=10)
        found = {starts.index(start) for f in fragments for start, _ in f.marks}
        assert found == expected, (tokens, words, distance)
