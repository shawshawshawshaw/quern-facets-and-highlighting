# What quern promises

This document is the authority. Where the code or another document disagrees with it, the code or the other document is
wrong. Names in `code` are defined in `quern/api.py` or in section 9. Sections 1 to 5 describe what the package does
today; sections 6 to 8 describe `Searcher.facets`, `Searcher.highlight` and `render`.

## 1. The model

A **document** has a *key* (a `str`) and *fields*. An index holds at most one document per key. The **state** of an index
is the list of its documents in the order of the `add` calls that stored them. `add` for an existing key removes the old
document and puts the new one at the end.

A `Searcher` is a picture of the state at the moment it was opened. Nothing that happens to the index later changes what
it returns.

**Transparency.** Everything a searcher returns is determined by the schema, the state and the arguments, as described
below. It does not depend on how documents are spread over the buffer and segments, on flushes, merges, saving and
loading, or on documents that were deleted or replaced.

`save(path)` writes the state to a file and `Index.load(path, config)` reads it. **Files saved by the shipped version of the
package stay readable**, and an index loaded from one does everything that is described here.

## 2. Documents

`add(key, fields)` raises `DocumentError`, and changes nothing, for a field that is not in the schema or a value of the
wrong type. `Text` and `Keyword` fields take a `str` or a sequence of `str`, `Number` fields an `int` or a sequence of `int`
(a `bool` is not an `int` here). A single value means a sequence of one. The **values** of a field are kept in order;
equal ones are kept too. The index does not share mutable objects with the caller.

`delete(key)` returns whether the key existed. `get(key)` is a new dict with a list of values for each field that has at
least one, or None.

## 3. Tokens, positions, terms

A value of a `Text` field is split into its **tokens**: the maximal runs of characters for which `str.isalnum()` is true. A
token has a *start* and an *end*, offsets in the value as it was given, and a *word*, the run after `str.lower()`.

Tokens have integer **positions**. The first token of a field has position 0. Inside a value, each position is one more than
the one before. The first token of a later value has the position of the last token before it, plus 1, plus the `gap` of the
field. A value without tokens has no effect on positions.

At the position of every token whose word is not in `stopwords`, the field has the word as a **term**, and also every entry
of `synonyms[word]`. Entries of `synonyms` are used as they are: not lowercased, not checked against the stopwords, not
expanded again. A token whose word is a stopword has a position but no term.

A `Keyword` field has each of its values as a term, exactly as it is, even if it is empty.

## 4. Queries

- `Term(field, text)` matches if the field has the term `text`. The text is not analysed. `Text` or `Keyword`.
- `Prefix(field, text)` matches if the field has a term that starts with `text`. `Text` or `Keyword`.
- `Phrase(field, text)`: the text is split into tokens like a value; tokens whose word is a stopword are dropped, but the others keep their
  positions. This gives phrase words w1 … wn at positions q1 … qn. An **occurrence** is an integer s such that the field has the
  term wi at position s + qi for every i. The query matches if n > 0 and there is an occurrence. `Text`.
- `Near(field, words, distance)` has 1 to 8 `words`. A word that ends in `*` *stands for* every term that starts with what is before the
  `*`; any other word stands for the term that is equal to it. A **witness** is a list of pairwise different positions p1 … pn, one for each word
  in `words`, equal words included, such that the field has at pi a term that the i-th word stands for, and the greatest position minus the smallest
  is at most `distance`. The query matches if there is a witness. `Text`.
- `Range(field, low, high)` matches if the document has a number in the field with low ≤ number ≤ high. None means no limit. `Number`.
- `Bool(must, should, must_not, filter)` matches if every query in `must` and `filter` matches, none in `must_not` matches, and, if `must`
  and `filter` are both empty and `should` is not, at least one in `should` matches. `Bool()` matches every document.

Every method that takes a query raises `QueryError` if a field in it is unknown or of the wrong kind, if the number of `words` is not 1 to
8, or if a `distance` is negative, anywhere in the query, whatever the index contains.

## 5. Search

`count(query)` is the number of matching documents. `search(query, limit)` returns the first `limit` matching documents by
descending score, equal scores in the order of the state; a `limit` below 1 raises `QueryError`. The **score** is `round(weight, 6)`, where the weight of `Bool` is the sum of the
weights of the matching queries in `must` and `should`, and otherwise, with all counts taken over the documents of the state:

- `Range`: 0. `Prefix` and `Near`: `boost`.
- `Term`: boost · idf(t) · norm(f). `Phrase`: boost · (idf(w1) + … + idf(wn)) · norm(f). Here f is the number of positions (`Text`) or values
  (`Keyword`) at which the document has the term, or the number of occurrences of the phrase;
  idf(t) = ln(1 + (N − df + 0.5) / (df + 0.5)), norm(f) = 2.2 · f / (f + 1.2 · (0.25 + 0.75 · L / A));
  df is the number of documents that have t in the field, L the number of tokens (`Text`) or values (`Keyword`) of the field in the document,
  N the number of documents in which L is above 0, and A the average of L over those N documents.

## 6. Facets

`facets(query, requests, selections)` answers several *requests* at once. `requests` maps names of the caller's choice to requests, and the result
has one `Facet` under each of these names. `selections` maps names of fields to selections.

**Paths.** The parts of a string are `value.split("/")`. The **nodes** of a value are its first part, its first two parts joined by `/`,
and so on up to the value itself. The *depth* of a node is the number of its parts.

**Selections.** A document *passes* a selection on a field if at least one of its values in that field fits: `AnyOf` (`Keyword`): the value is one of
`values`; `Below` (`Keyword`): one of the nodes of the value is one of `nodes`; `Within` (`Number`): the number lies in one of `spans`.
A number x lies in a `Span` if low ≤ x < high; None means no limit.

**The documents of a request** are those that match the query and pass the selections on all fields *other than the field of the request*. A selection
never restricts the requests for its own field, so that a user who has picked one brand still sees what the other brands offer.

**Measure.** M(D), for a set D of documents, is the number of documents in D or, if the request has `distinct=g`, the number of different
values that the documents in D have in the `Keyword` field g. A document without a value in g adds nothing; one with several adds them all.

**Relevant values.** For `Values`, all values of the field. For `Tree`, the values that have `under` as one of their nodes and are deeper than it;
if `under` is empty, all values. For `Ranges`, all numbers of the field.

**Buckets.** A relevant value *falls* into these buckets:

- `Values`: the bucket labelled with the value.
- `Tree`: the bucket labelled with the node of the value that is one level deeper than `under` (of depth 1 if `under` is empty).
- `Ranges`: the bucket of every span it lies in. There is one bucket per span, labelled with it, in the order of the request; equal spans have
  a bucket each.

The **count** of a bucket is M of the documents of the request with at least one value that falls into it. `Ranges` returns all its buckets.
`Values` and `Tree` return the buckets whose count is at least `min_count`, by descending count, equal counts by ascending label (in the order of
`str`), and of these the first `limit`.

In a `Facet`, `total` is M of all documents of the request, `missing` is M of those without a relevant value, and `others` is M of
those with at least one relevant value that falls into none of the returned buckets.

`QueryError` is raised for an unknown field or one of the wrong kind in a request (`distinct` included) or a selection, and for a `limit` or `min_count` below 1.

## 7. Highlights

`highlight(query, key, field, size, count)` returns pieces of the values of a `Text` field that show why a document matches. It returns
an empty list if there is no document `key` or it does not match the query. `QueryError` is raised if the field is unknown or not `Text`, or if
`size` or `count` is below 1.

**Clauses.** The query is *active*. If a `Bool` is active, those of its `must` and `should` that match the document are active too;
its `filter` and `must_not` never are. The **clauses** are the active queries of the kinds `Term`, `Prefix`, `Phrase` and `Near` on `field`. Queries that
compare equal are one clause, however often they occur; queries that differ only in `boost` are different clauses.

**Marks.** A clause *marks* tokens of the field in this document:

- `Term`: every token that has the term at its position. `Prefix`: every token that has a term at its position that starts with the text.
- `Phrase`: the tokens at the positions s + q1 … s + qn of every occurrence s. (Stopwords inside a phrase are not marked.)
- `Near`: every token whose position is in at least one witness.

A token is *marked* if a clause marks it.

**Cores.** A core is a run of one or more consecutive tokens of one value; its length, the end of its last token minus the start of its first, is
at most `size`. Its **score** is the sum of `boost` over the different clauses that mark at least one of its tokens. `highlight`
chooses at most `count` cores, no two with a common token. Among all such choices it takes the one with

1. the greatest total score; among these
2. the fewest cores; among these
3. the smallest total length; among these
4. the earliest: write each choice as the list of its cores, each as (index of the value, start, end), in ascending order; the smallest list wins.

**Fragments.** Every chosen core becomes a `Fragment`, in ascending order. `value` is the index of the value among the values of the field, `score` is the score of
the core. The core is extended by whole tokens of the same value, marked or not. This is done from the first core to the last; r is `size` minus the length of the core:

1. `start` is the start of the earliest token that starts at or after (start of the core) − r // 2 and, if there is a fragment before it in the same value,
   after the `end` of that fragment.
2. `end` is the end of the last token that ends at or before `start` + `size` and, if there is another core after it in the same value, before the start of that core.

`marks` are the pairs (start, end) of all marked tokens in the fragment, in order.

`render(value, fragment, before, after)` is the text of the fragment as HTML, `value` being the value that the fragment belongs to: its text with `html.escape` applied, and with `before` and `after`,
which are not escaped, around every mark.

## 8. Work

The **work** of a call is the number of bytecode instructions that are executed in the modules of the package during the call. It does not depend on the
machine. This function measures it:

```python
def work(call: Callable[[], object]) -> int:
    package = str(Path(quern.__file__).parent)
    count, monitoring = 0, sys.monitoring

    def step(code: CodeType, offset: int) -> object:
        nonlocal count
        if not code.co_filename.startswith(package):
            return monitoring.DISABLE
        count += 1
        return None

    monitoring.use_tool_id(4, "work")
    monitoring.register_callback(4, monitoring.events.INSTRUCTION, step)
    monitoring.set_events(4, monitoring.events.INSTRUCTION)
    try:
        call()
    finally:
        monitoring.set_events(4, 0)
        monitoring.register_callback(4, monitoring.events.INSTRUCTION, None)
        monitoring.free_tool_id(4)
    return count
```

Built-in functions are not counted, but what they do must not grow faster than the limits either: no call that the limits cover, on up to 100 000 documents or tokens, takes
more than 60 seconds of processor time, or makes the process grow by more than 1 GB.

The limits hold for every searcher that was opened when the buffer was empty, on an index with up to 100 000 documents, and for all arguments; lg is the logarithm to base 2 and S the number of segments.

**`facets`** takes at most twice the work of a call of `count(query)` on the same searcher just before it, plus

    30 000 + 2 000·S + 5 000·q + 100·n·(1 + q) + 100·w + 80·y·lg(y + 2)

where n is the number of documents that match the query, q the number of requests and selections, and w is the sum of

- for each request and each selection: the number of values that the n documents have in its field, where a value counts as often as it has nodes for `Tree` and `Below`;
- for each request with `distinct`: over the n documents, the number of values in the field of the request times the number of values in the distinct field, plus the latter;
- the number of all `spans`, `values` and `nodes` in the requests and selections.

y is the part of w that belongs to the `Ranges` requests and the `Within` selections.
It does not depend on how many documents or different values the index has beyond that.

**`highlight`** takes at most

    30 000 + 2 000·S + 400·(t + u + g) + 4 000·m·c

where t is the number of tokens and values in all fields of the document, plus the number of terms at them; u is the number of queries in the query, itself and all nested ones counted, plus the number of words in its `Phrase` and `Near` queries;
g is the number of pairs of a term at a token or value of the document and a `Term`, `Prefix` or word of a `Phrase` or `Near` in the query, such that the term is the one asked for, or one that the prefix or word stands for;
m is the number of marked tokens and c the number of clauses that mark at least one token.

It does not depend on `size`, on `count`, on `distance` or on the number of other documents.

## 9. Interface

`Index`, `Searcher`, `render` and all names of `api.py` can be imported from `quern`.

```python
class Index:
    def __init__(self, schema: Schema, config: Config = Config()) -> None
    def add(self, key: str, fields: Fields) -> None
    def delete(self, key: str) -> bool
    def flush(self) -> None                 # turns the buffer into a segment
    def merge(self) -> None                 # turns the buffer and all segments into one segment, or none if there is no document
    def segment_count(self) -> int          # without the buffer
    def searcher(self) -> Searcher
    def save(self, path: str) -> None
    @classmethod
    def load(cls, path: str, config: Config = Config()) -> Index        # raises FormatError if the file is not a saved index

class Searcher:
    def count(self, query: Query) -> int
    def search(self, query: Query, limit: int = 10) -> list[Hit]
    def get(self, key: str) -> dict[str, list[Value]] | None
    def facets(self, query: Query, requests: Mapping[str, Request], selections: Mapping[str, Selection] = {}) -> dict[str, Facet]      # new
    def highlight(self, query: Query, key: str, field: str, size: int = 160, count: int = 3) -> list[Fragment]                         # new

def render(value: str, fragment: Fragment, before: str = "<em>", after: str = "</em>") -> str                                          # new
```

`quern.parser.parse_query(text, default_field)` and the command line (`python -m quern`) are described in `README.md`.

**Not covered.** The contract says nothing about a `boost` below 1 or above 1000, a negative `gap`, a `buffer_docs` below 1 or a `merge_factor` below 2, numbers outside the range of 64-bit signed integers, queries nested more than 50 levels
deep, or arguments whose type contradicts the signatures, except where a `DocumentError` is specified.
