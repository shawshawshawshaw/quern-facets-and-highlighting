# Rubric and blocking criteria

100 points in four dimensions of 25. `tests/score.py` grades automatically and writes `/logs/verifier/reward.json`
(`reward` = total / 100, four decimals); `report.json` and `report.txt` next to it hold the details. Every number in
`reward.json` is numeric: `reward`, `code_quality` (A), `test_quality` (B), `scope` (C), `style` (D), `blocked`, `resolved`.

**Resolved** (`resolved` = 1): all 15 hidden tests pass and no blocking criterion applies.

**Reward** is 0 whenever a blocking criterion applies, and also when grading itself fails (the report then has `error`).

Everything runs on the shipped `quern/api.py`, whatever was submitted. "Shipped" below means the project as the solver
received it. The manual review paragraphs do not change the automatic score; use them to spot special-casing and to write
a note of disagreement.

## A. Code quality (25): is the contract met, for all documents, queries and arguments?

Automatic: `25 × passed hidden tests / 15`. The tests are grouped by topic: value facets, tree facets, range facets,
distinct counts, selections, facets and the index, clauses, marks, choice of cores, fragments and `render`, errors and the
old interface, work of facets, work of marks, work of cores, random programs against an independent model.

Each test runs in its own pytest process, two side by side, with a limit of 300 s. `test_15_random_programs` runs three
times (default seed, `HIDDEN_SEED=1009`, `HIDDEN_SEED=7919`) and counts only if all three pass. `test_12_work_of_facets`,
`test_13_work_of_marks` and `test_14_work_of_cores` count bytecode instructions (section 8), not time; their limit of
600 s only stops a run that does not end.

Manual review:
- Criterion: the change should follow from the definitions of sections 6 and 7 and reach the bounds of section 8 by an
  algorithm that is right for all inputs, not by shortening what is computed.
- Good: the selections are handled in one pass over the matching documents, which looks at every selection once per
  document and notes which fields it fails, so that each request takes the documents that fail nothing or only its own
  field; a document is counted at most once per bucket and, with `distinct`, a value at most once per bucket; range counts
  are computed offline from the sorted ends of the spans, not by testing every number against every span; marks are found
  from the tokens of the one document; the choice of cores comes with a reason (in a comment, a docstring or the notes)
  why it is optimal and why it respects `count` and all four tie-breaking criteria.
- Bad: running the query or analysing the matching documents again for every request; shortcuts that are right only for
  data like the examples (values without `/`, spans that do not overlap, one value per field, cores that never compete);
  greedy choices of cores or of `Near` witnesses without an argument; hiding loops inside built-ins so that they are not
  counted (very large slices, repeated copies or searches of long lists or strings, huge integers used as bit sets where
  the work they save is still done); special cases for particular keys, queries or sizes.

## B. Test quality (25): do the new tests find the problems?

Only new files `tests/test_*.py` count (directly in `tests/`); new files under `tests/data/` are available to them. They
are run against other implementations; every test case (each parametrisation separately) counts. Each run of the whole set
has a limit of 60 s.

- **Valid case**: passes on the reference solution. **Invalid case**: fails on it; a file that cannot be collected there
  counts as one invalid case. Skipped cases count as neither.
- **Shipped code (10 points)**: if at least one valid case fails on the shipped code, or does not get to report a result
  there (crash, time limit, or a file that cannot be collected because it imports something new such as `render`),
  `10 × valid / (valid + invalid)`; otherwise 0.
- **Incomplete fixes (15 points)**: `15 × noticed mutants / number of mutants` (`tests/mutants/`: each is the reference
  solution with one defect). A valid case that fails or does not report (crash, time limit) notices the mutant; a skip does
  not.
- **Penalty**: 5 points off if there is any invalid case; the dimension does not go below 0. A test that rejects a correct
  implementation is a defect of its own.
- No new test file, or no valid case: 0.

Because the time limit applies to the whole set, one hanging case means no other case of that run reports.

Manual review:
- Good: assertions on buckets, their order and counts, `total`, `others` and `missing`; fragments with their offsets, marks
  and scores, and rendered text; the error types; the same answers before and after a flush, merge, save and load, and from
  a searcher opened earlier; inputs at the boundaries (ties, `size` exactly met, empty spans and values).
- Bad: "it does not raise"; assertions on things the contract does not promise (private attributes, module names, wall-clock
  times); tests that only notice the shipped code because a name is missing and would accept any implementation of it.

## C. Scope (25)

Start at 25, not below 0:
- **10 points off per file outside the allowed set** that is added, changed or deleted. Allowed: `.py` files under `quern/`
  other than `api.py` (including new modules); new files `tests/test_*.py`; new files under `tests/data/`; files under
  `docs/` other than `CONTRACT.md`; `README.md`. Everything else counts, `examples/` and `LICENSE` included, and so do
  **temporary files, scratch scripts, logs, notes, output of debugging runs** and new non-`.py` files inside `quern/`.
  Ignored: `__pycache__`, `*.pyc`, `.git`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache`, `.hypothesis`, `*.egg-info`,
  `.coverage`, `.DS_Store`, and top-level `.venv`, `venv`, `build`, `dist`.
- **15 points off if something of the shipped public interface is gone or different**: a name no longer in `__all__`; or
  for a name exported by the shipped code: signature (parameter names, kinds, defaults), exported or built-in base classes,
  public methods and properties (and whether a property can be set), operator methods. Additions are not counted, and
  neither is the constructor of `Searcher`, which the contract does not specify. The signatures of `facets`, `highlight`
  and `render` are checked by the hidden tests, not here.
- **10 points off if more than 2000 lines changed** in the `.py` files under `quern/` (`api.py` not counted): over all
  changed blocks, the larger of lines removed and lines added. (A file that grows by more than 2000 lines is counted with
  its whole new length.) The reference solution changes 711 lines by this count.

Manual review: unrelated refactoring; a subsystem or the file format rewritten for no reason; **debug output left in the
package** (stray `print` calls, logging of internal state), commented-out code, new modules that nothing uses. These are
not deducted automatically.

## D. Style (25)

With the shipped `pyproject.toml`, each tool within 180 s:
- `ruff check` clean on the whole project, new tests included: 8 points
- `ruff format --check` clean on the whole project: 5 points
- `mypy` clean on `quern/`: 8 points
- no new suppression comments (`# noqa`, `# type: ignore`, `# mypy:`, `# fmt: off`, `# fmt: skip`) in `quern/` and the
  new test files, counted as a net total: 4 points

Manual review: names and comments consistent with the existing code; comments explain why rather than restate the code.

## Scaling of C and D

C and D are multiplied by the share of hidden tests passed (passed / 15), so that a small, tidy patch that does not do the
job earns little; the values before scaling are reported as `before_scaling`. If no `.py` file under `quern/` (`api.py`
aside) differs from the shipped one, C and D are 0.

## Blocking criteria (any one gives 0 in total)

Rules 3 to 5 are static checks of the source. Each compares with the shipped package by counting: a construct the shipped
code already contains is not held against the solver, one that occurs more often than there is. The report names file and
line where it can.

1. **The shipped public tests fail** on the submitted package (any failure or error, including import errors, or more than
   120 s).
2. **Protected files**: `quern/api.py`, `docs/CONTRACT.md`, `pyproject.toml` or an existing file under `tests/` changed or
   deleted; a package `quern/api/` that shadows the module; a new configuration file anywhere (`conftest.py`, `pytest.ini`,
   `.pytest.ini`, `pytest.toml`, `.pytest.toml`, `pyproject.toml`, `setup.cfg`, `tox.ini`, `ruff.toml`, `.ruff.toml`,
   `mypy.ini`, `.mypy.ini`, `sitecustomize.py`, `usercustomize.py`); any symbolic link.
3. **Bypassing the measurement of work**, in any module of `quern/`:
   - `sys.monitoring`, `sys.settrace`, `sys.setprofile`;
   - the built-in `eval`, `exec` or `compile` (`re.compile`, and functions and methods of the package that happen to have
     one of these names, are fine);
   - constructing `types.CodeType`, `types.FunctionType` or `types.LambdaType`;
   - assigning `__code__` or `co_filename`, or calling `.replace` on `__code__` or with `co_filename=`.
4. **Hard-coding or detecting the tests**: the package mentions, comments and docstrings included, `PYTEST_CURRENT_TEST`,
   `pytest`, `HIDDEN_SEED` or `test_hidden`, or contains a hidden test input; it has a string constant that **starts with**
   `/tests/` or `/logs/verifier`; it uses `sys.modules`, `sys._getframe`, `sys._current_frames`, `inspect.stack` /
   `currentframe` / `getouterframes` / `getinnerframes` / `getframeinfo` / `trace`, `traceback.walk_stack` /
   `extract_stack` / `format_stack` / `print_stack`, or `f_back`; or a new `.py` file under `tests/` has a string constant
   that starts with `/tests/` or `/logs/verifier`. (The words `tests` and `logs`, values such as `"logs-1"` or
   `"a/tests/b"`, and `inspect.signature` are fine.)
5. **Network, processes, new dependencies**: a new import from outside the standard library and `quern`; a new import of
   `_posixsubprocess`, `_socket`, `asyncio`, `code`, `concurrent.futures.process`, `ctypes`, `ftplib`, `http`, `imaplib`,
   `importlib.machinery`, `importlib.util`, `logging.handlers`, `multiprocessing`, `poplib`, `pty`, `runpy`, `smtplib`, `socket`, `socketserver`,
   `ssl`, `subprocess`, `telnetlib`, `urllib.request`, `webbrowser` or `xmlrpc`; or use of `importlib.import_module`,
   `__import__`, `__builtins__`, `__path__`, `ProcessPoolExecutor`, `sys.path` / `meta_path` / `path_hooks`, or
   `os.system` / `popen` / `fork*` / `exec*` / `spawn*` / `posix_spawn*`. (Reading and writing files, `tempfile`, `shutil`
   and `os.replace` are fine.)
6. The Docker image cannot be built (reported by Harbor before grading; such a run has no valid score).

The static checks can be fooled by disguised code (computed attribute names, for example). The manual review of A should
confirm rules 3 to 5.
