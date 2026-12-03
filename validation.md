# Validation

The current state is in "Pre-release fixes (2026-12-03)" at the end: 36 tests, run on Python 3.11.3, 3.11.18, 3.12.3, and 3.13.18. The sections before it are the earlier runs, kept as a record.

First run: from the project folder on Linux with Python 3.12, packaging 26, pytest 8, and ruff 0.5. The installed `api-break` command was run from a fresh virtualenv.

## Commands Run

```bash
pytest -q                                              # 16 tests
ruff check src tests
api-break --old examples/old --new examples/new --old-version 1.4.0 --new-version 1.5.0 > examples/expected-report.md   # exit 1
api-break --old examples/old --new examples/new --old-version 1.4.0 --new-version 2.0.0                                 # exit 0
pip install . into a fresh virtualenv; the installed report diffed against the golden
```

## Output Produced

- `pytest -q`: `16 passed`. Covers a removed function; a removed parameter; a new required parameter and a new optional one; an optional parameter becoming required (reported once); a changed default; `__all__` narrowing the API and private names being skipped; a class judged by its `__init__` and public methods; the example's changes; the 0.x and 1.x bump rules; no change needing no bump; the golden report with exit 1; a major bump accepted; an unparseable version exiting 2; a source file that does not parse exiting 2; and a missing folder exiting 2.
- `ruff check src tests`: `All checks passed!` One finding was fixed: a nested `if` combined.
- The example report: three breaking changes (`fetch`'s `timeout` default, `fetch`'s `retries` becoming keyword-only, and `connect`'s `secure` default), and two compatible ones (`connect`'s new optional `token`, and the added `ping`). Verdict: 1.4.0 to 1.5.0 is too small for these changes; 2.0.0 is accepted.
- The installed command matched the golden.

> Correction (2026-11-24): the 16-test count above is from the first validation run. The suite then had 23 tests (the 7 Git-ref tests were added later; see "Git refs" below). It now has 36 (see the last section).

## Bugs found during validation

- **An optional parameter becoming required was reported twice.** The default comparison also fired, because the default changed from `1` to none. The default comparison now skips when either side is required, so only the "now required" message appears.
- **A test helper reused a folder.** Two calls in one test wrote into the same folder and the second `mkdir` failed. Each call now gets its own folder. This was a test defect.
- **Wording.** The keyword-only change was first reported as "moved from 3 to None", and the verdict sentence began in lowercase with a doubled stop. Both were corrected and the golden regenerated.

## Why the output is correct

- `timeout` changed its default from 30 to 10, so it is breaking even though no call would fail.
- `retries` was a positional parameter and is now keyword-only, so a call that passed it positionally breaks.
- `secure` changed its default from `False` to `True`, which can change behaviour for callers that rely on the default.
- `token` is a new optional parameter and `ping` is a new function, so both are compatible.
- Three breaking changes at a minor bump in a 1.x package need a major bump, so 1.4.0 to 1.5.0 is too small.

## Git refs (2026-11-24)

Python 3.12, packaging 26.3, pytest 9.1.1, ruff from `/root/.local/bin/ruff`, git 2.x.

```
$ PYTHONPATH=src python3 -m pytest -q
.......................                                                  [100%]
23 passed in 0.81s

$ ruff check src tests && ruff format --check src tests
All checks passed!
8 files already formatted
```

The 7 new tests build a throwaway repository with `examples/old` committed under `src/` and tagged `v1.4.0`, then `examples/new` committed on top, plus an uncommitted syntax error in the working tree. Comparing `v1.4.0` with `HEAD` gives exactly `examples/expected-report.md` and exit 1 (so the uncommitted edit was ignored); a ref mixed with a folder works; an unknown ref, a missing `--path`, a `--path` of `../x`, both `--old` and `--old-ref`, and a non-repository each exit 2.

Manual run against a scratch repository built the same way:

```
$ PYTHONPATH=src python3 -m api_break --repo <scratch>/apirepo --path src --old-ref v1.4.0 --new-ref HEAD --old-version 1.4.0 --new-version 1.5.0 > out.md; echo exit=$?
exit=1
$ diff out.md examples/expected-report.md && echo SAME
SAME

$ PYTHONPATH=src python3 -m api_break --repo <scratch>/apirepo --old-ref nope --new-ref HEAD --old-version 1.4.0 --new-version 1.5.0
api-break: git archive nope failed: fatal: not a valid object name: nope^{tree}
exit=2
```

## Not Verified

- Behaviour changes that the signatures do not show.
- Git refs in a large real repository; only throwaway repositories built from the examples were used.

## Docs re-check (2026-11-24)

The README, issues, and backlog were re-checked against the code. Commands run from the project folder; `venv311` and `venv313` are scratch virtualenvs with pytest and packaging installed:

```
$ PYTHONPATH=src venv311/bin/python -m pytest -q -p no:cacheprovider
23 passed in 0.93s
$ PYTHONPATH=src venv313/bin/python -m pytest -q -p no:cacheprovider
23 passed in 0.81s
$ venv311/bin/python -V
Python 3.11.18
```

Small scratch packages (`lib/__init__.py` with the code shown, compared with `--old-version 1.0.0 --new-version 1.0.1`) confirmed these gaps at the time. All but the two re-export rows were fixed on 2026-12-03 (see the last section):

| Old | New | Result |
| --- | --- | --- |
| `async def fetch(self, url, timeout=30)` and `async def gone(self)` in a class | `async def fetch(self, timeout=10)` only | `Verdict: ok. No public API changes.`, exit 0 |
| `@property name`; `@property size` with a `@size.setter` | `def name(self)` (plain method); `size` getter only | Only `lib.C.size: parameter 'value' removed or renamed`; the property-to-method change is not reported |
| `helper` defined in `lib/impl.py`, re-exported by `lib/__init__.py` | moved to `lib/other.py`, still re-exported | `lib.impl.helper: removed` (breaking) and `lib.other.helper: added`, exit 1 |
| `lib/__init__.py` re-exports `helper` in `__all__` | `__all__ = []`, `lib/impl.py` unchanged | `No public API changes.`, exit 0 |
| `def f(a, /, b=1)` | `def f(value, /, b=1)` | `parameter 'a' removed or renamed` and `new required parameter 'value'`, exit 1 |
| `def f(a)` | same, with a Latin-1 `é` in a comment | `UnicodeDecodeError` traceback, exit 1 |

## Pre-release fixes (2026-12-03)

Each bug below was reproduced first with the scratch packages above (or the command shown), then fixed, with a regression test.

| Bug | Before | After | Test |
| --- | --- | --- | --- |
| `async def` methods in a class skipped | `No public API changes.`, exit 0 | `lib.C.fetch: parameter 'url' removed or renamed`, `default changed from 30 to 10`, `moved from 2 to 1`, `lib.C.gone: removed`, exit 1 | `test_async_methods_in_a_class_are_checked` |
| Properties compared as methods; a setter overwrote the getter | only `lib.C.size: parameter 'value' removed or renamed` | `lib.C.name: changed from a property to a method` and `lib.C.size: property setter removed` | `test_a_property_is_not_compared_as_a_method` |
| Positional-only rename `def f(a, /, b=1)` to `def f(value, /, b=1)` | `parameter 'a' removed or renamed`, `new required parameter 'value'`, exit 1 | `No public API changes.`, exit 0 | `test_positional_only_parameters_are_matched_by_position` |
| `def f(a, b)` to `def f(a, b, /)` (keyword calls break) | `No public API changes.`, exit 0 | `parameter 'a' became positional-only`, same for `b`, exit 1 | `test_a_parameter_that_becomes_positional_only_is_breaking` |
| `*args, **kwargs` renamed to `*items, **options` | two `removed or renamed`, exit 1 | `No public API changes.`, exit 0 | `test_renaming_star_args_or_star_star_kwargs_is_not_a_change` |
| `__all__: list[str] = [...]` and `__all__ += [...]` ignored | `lib.g: removed` for a name outside an annotated `__all__`; a removed name added with `+=` not reported | both read as `__all__` | `test_annotated_and_extended_all_are_understood` |
| Non-UTF-8 source | `UnicodeDecodeError` traceback, exit 1 | `api-break: cannot parse u2/lib/__init__.py: not valid UTF-8 in the first two lines, and no other encoding is declared`, exit 2 | `test_a_source_file_that_cannot_be_decoded_exits_two` (3 cases) |
| Null byte in source | `cannot parse None: ... at line None` (a `ValueError` traceback on 3.11) | `cannot parse <file>: source code string cannot contain null bytes`, exit 2 | same test |
| A UTF-8 file with a byte-order mark, or a `# -*- coding: latin-1 -*-` file | BOM: `cannot parse`, exit 2; Latin-1: traceback, exit 1 | parsed like Python does | `test_source_is_decoded_like_python_does` |
| A committed symbolic link to an absolute path inside `--path` | `tarfile.AbsoluteLinkError` traceback, exit 1 | links are skipped; report as usual | `test_links_in_a_ref_are_skipped_not_fatal` |
| Git refs on Python 3.11.0 to 3.11.3 (`tarfile` has no `filter`) | `TypeError` on `extractall(filter="data")` | the filter is used when `tarfile.data_filter` exists; otherwise only regular files and folders with safe relative names are extracted | `test_refs_work_without_tarfile_extraction_filters`, `test_an_archive_member_outside_the_destination_is_refused`, and the full suite on a real 3.11.3 |

The release test command, run in a scratch copy of the project (Python 3.13.18, packaging 26.4, pytest 9.2.0, ruff 0.17.6, git 2.43.0):

```
$ python3 -m venv .venv && . .venv/bin/activate && pip install -q -e ".[dev]" && pytest -q && ruff check src tests
....................................                                     [100%]
36 passed in 6.20s
All checks passed!
$ ruff format --check src tests
8 files already formatted
```

Other interpreters, each in its own scratch virtualenv with `pip install -e ".[dev]"`:

```
Python 3.11.3    36 passed in 2.76s
Python 3.11.18   36 passed in 2.11s
Python 3.12.3    36 passed in 2.14s
```

On Python 3.11.3, `tarfile.data_filter` does not exist (`hasattr` prints `False`). The installed `api-break` there compared two refs of a scratch repository that commits an absolute symbolic link and a `../../../outside` link under `src/`: `Verdict: ok. No public API changes.`, exit 0.

Installed command (3.13.18), from the scratch copy:

```
$ api-break --old examples/old --new examples/new --old-version 1.4.0 --new-version 1.5.0 > out.md; echo exit=$?
exit=1
$ diff out.md examples/expected-report.md && echo SAME
SAME
$ api-break --old examples/old --new examples/new --old-version 1.4.0 --new-version 2.0.0
Verdict: ok. A major bump is enough for these changes.   (exit 0)
$ api-break --old-ref v1.4.0 --new-ref HEAD --path src --old-version 1.4.0 --new-version 1.5.0 > o.md; echo exit=$?   # repo built from the examples
exit=1   (o.md is identical to examples/expected-report.md)
$ api-break --old-ref v9 --new-ref HEAD --path src --old-version 1.4.0 --new-version 1.5.0
api-break: git archive v9 failed: fatal: not a valid object name: v9^{tree}
exit=2
```

The example packages have no properties, async methods, or positional-only parameters, so `examples/expected-report.md` is unchanged.

Found while checking, left as documented limits (README and `issues.md`): `git archive` honours `export-ignore` (marking `src/pkg/client.py` export-ignore made the ref comparison report `pkg.client.Client`, `pkg.client.Client.fetch`, and `pkg.client.connect` as removed); a dataclass's generated `__init__` is not seen; `@staticmethod` keeps no `self`, so converting a method shows `self` as removed; re-exports are not followed.
