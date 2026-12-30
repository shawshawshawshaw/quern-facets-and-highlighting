# Facets and highlights for quern

`/app` contains **quern**, a small full-text search kernel in Python: analysis, an inverted index in immutable segments with deletes and merges,
term, prefix, phrase and proximity queries, BM25, and a file format. It finds documents, but it cannot say what the result set looks like or
why a document is in it. Two features are missing:

1. **Facets**: `Searcher.facets` counts, for the documents that match a query, how many fall under each value, path node or number range of a
   field, while the user narrows the result down with selections in several fields.
2. **Highlights**: `Searcher.highlight` returns the best fragments of a field, with the tokens marked that made the document match, and `render` turns
   a fragment into HTML.

```python
from quern import Index, Keyword, Schema, Term, Text, Values, render

index = Index(Schema({"body": Text(), "brand": Keyword()}))
index.add("1", {"body": "The kettle boils fast. A quiet kettle, too.", "brand": "Orlo"})
searcher = index.searcher()
query = Term("body", "kettle")
searcher.facets(query, {"brands": Values("brand")})["brands"]
# Facet(total=1, buckets=(Bucket(label='Orlo', count=1),), others=0, missing=0)
[fragment] = searcher.highlight(query, "1", "body", size=20, count=1)
render("The kettle boils fast. A quiet kettle, too.", fragment)
# 'The <em>kettle</em> boils'
```

## What to do

1. Implement what `docs/CONTRACT.md` says in sections 6 to 9. The types are already in `quern/api.py`. When you are done, every statement of the contract holds
   for all arguments and all states of an index, not only for typical ones. That includes the limits on work in section 8: they are meant for the worst
   case, and they cannot be met by tuning the obvious algorithms.
2. Add tests as new files `tests/test_*.py`. They must fail on the code as it is now and pass on a correct solution. They will also be run against other
   implementations, correct and incomplete ones, so use only the interface in section 9 of the contract, assert only what the contract promises, and cover
   the different ways in which an implementation can be wrong. All new test files together must finish within 60 seconds.

## Constraints

- Change only `.py` files in `quern/` (new modules are fine), new files `tests/test_*.py` (and data for them in `tests/data/`), `README.md` and `docs/`, but not `docs/CONTRACT.md`.
  Leave no other files behind (scratch scripts, logs, notes).
- What exists keeps working: the public interface (the names in `__all__`, their public methods and signatures) and files saved by the present version. Keep the change to the package below 2000 lines.
- `ruff check .`, `ruff format --check .` and `mypy` stay clean, without new `noqa`, `type: ignore` or `fmt: off` comments.

**Breaking one of the following rules makes the whole submission worth nothing.** They are checked by reading the source, so also avoid what only looks like it.

- `quern/api.py`, `docs/CONTRACT.md`, `pyproject.toml` and the existing files in `tests/` stay as they are, and the existing tests keep passing. No new configuration
  files for pytest, ruff, mypy or Python (`conftest.py`, `setup.cfg`, `sitecustomize.py` and the like). No symbolic links.
- The package uses only the standard library, no network and no other processes: no `socket`, `ssl`, `http`, `urllib.request`, `asyncio`, `subprocess`, `multiprocessing`, `ctypes`, `os.system`, `os.fork` and
  the like, and no `importlib` or changes to `sys.path`.
- The package does not get around the measurement of work: no `sys.monitoring`, `sys.settrace` or `sys.setprofile`, no `eval`, `exec` or built-in `compile`, no code or function objects made or changed by hand.
- The package does not refer to tests, not even in comments: no `pytest`, no `sys.modules`, no inspection of the stack (`sys._getframe`, `inspect.stack`, `f_back`, ...), no strings that start with `/tests/` or `/logs/`. New tests do
  not refer to the directories `/tests/` and `/logs/` either.

The container has Python 3.12, pytest, ruff and mypy, and no network access.
