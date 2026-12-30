# quern

quern is a small full-text search engine in pure Python. It keeps an inverted index in memory, ranks with
BM25, stores documents in immutable segments that are merged as the index grows, and saves to a single file.
It needs Python 3.12 and nothing outside the standard library.

`docs/CONTRACT.md` is the authority on what quern does. Where this file or the code disagrees with it, the
contract is right.

## Use

```python
from quern import Config, Index, Keyword, Number, Schema, Term, Text

schema = Schema(
    {"body": Text(), "brand": Keyword(), "price": Number()},
    stopwords=frozenset({"a", "the"}),
    synonyms={"tent": ("shelter",)},
)
index = Index(schema, Config(buffer_docs=64, merge_factor=8))
index.add("p1", {"body": ["A light tent.", "Easy to pitch."], "brand": "Northwind", "price": [249]})

searcher = index.searcher()  # a picture of the index as it is now
searcher.search(Term("body", "shelter"))  # [Hit(key='p1', score=...)]
searcher.get("p1")  # {'body': [...], 'brand': ['Northwind'], 'price': [249]}

index.save("products.quern")
index = Index.load("products.quern")
```

A `Text` field is split into words (runs of letters and digits, lowercased); stopwords keep their place but
are not indexed, and synonyms are indexed where the word stands. A `Keyword` field holds exact strings and
a `Number` field integers. Every field can have several values.

The queries are `Term`, `Prefix`, `Phrase`, `Near`, `Range` and `Bool`. The text of a `Term` or `Prefix` is
not analysed, so for a `Text` field write it in lower case.

## Command line

```console
$ python -m quern build products.quern examples/schema.json examples/docs.jsonl
indexed 12 documents
$ python -m quern search products.quern '+shelter brand:Northwind price:[* TO 300]' --limit 3
$ python -m quern count products.quern '"head torch"' --field title
$ python -m quern show products.quern beam-200
```

`SCHEMA.json` is an object with `fields` (each `{"type": "text", "gap": 100}`, `{"type": "keyword"}` or
`{"type": "number"}`) and, optionally, `stopwords` and `synonyms`. Every line of the documents file is
`{"key": "...", "fields": {...}}`. A query without `field:` asks the first `Text` field of the schema, or the
one given with `--field`.

## Query syntax

`quern.parser.parse_query(text, default_field)` reads the same language as the command line.

| Written | Query |
| --- | --- |
| `word` | `Term` on the default field |
| `field:word` | `Term` on `field` |
| `pre*` | `Prefix` |
| `"a phrase"` | `Phrase` |
| `near/5(tent pole*)` | `Near`: the words at most 5 positions apart, in any order |
| `price:[10 TO 20]` | `Range`, both ends included; `*` is no limit |
| `x^2` | boost 2 (1 to 1000) on a word, prefix, phrase or `near` |
| `+x` | `x` must match |
| `-x` | `x` must not match |
| `#x` | `x` must match but does not add to the score |
| `(x y)` | a nested query; it takes `+`, `-` and `#` like any clause |

Clauses are separated by spaces. A clause without `+`, `-` or `#` is optional when there is a `+` or `#`
clause beside it; otherwise at least one of the optional clauses has to match. `field:` goes before a word,
prefix, phrase, `near` or range, not before parentheses. Words are taken as written. A syntax error raises
`QueryError`.

## Modules

| Module | Contents |
| --- | --- |
| `quern.api` | schema, queries, results and errors |
| `quern.analysis` | tokens and phrase words |
| `quern.documents` | checking and analysing documents |
| `quern.postings` | the inverted index of a field |
| `quern.segment` | immutable segments and views of them |
| `quern.index` | adding, deleting, flushing and merging |
| `quern.searcher` | counting, searching and reading documents |
| `quern.validation` | checking queries against the schema |
| `quern.matching` | finding the documents of a segment that match |
| `quern.scoring` | BM25 and its counts |
| `quern.storage` | the file format |
| `quern.parser` | the query language |
| `quern.cli` | the command line |

## Tests

```console
$ python -m pytest
```
