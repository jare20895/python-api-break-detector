# python-api-break-detector

`api-break` compares the public API of two versions of a Python package and checks that the version bump is large enough for what changed. It reads the source with `ast`, so it never imports or runs the package.

Breaking changes often ship in a minor release because nobody noticed a removed parameter. This catches them before the release goes out.

## Safe Public Boundary

Reads two local source folders (or two Git refs, exported with `git archive` to a temporary folder) and parses their Python files. It does not import, execute, or install the code, and it makes no network request. It changes nothing.

## Install

```bash
pip install .
# or, for development
pip install -e ".[dev]"
```

Requires Python 3.11 or later and `packaging`; comparing Git refs also needs Git. The test suite has been run on Python 3.11.3, 3.11.18, 3.12.3, and 3.13.18 on Linux (see [validation.md](validation.md)).

## Usage

```bash
api-break --old path/to/v1/src --new path/to/v2/src --old-version 1.4.0 --new-version 1.5.0
```

The `--old` and `--new` folders hold the package (the folder that contains the top-level package directory).

### Comparing Git refs

```bash
api-break --old-ref v1.4.0 --new-ref HEAD --path src --old-version 1.4.0 --new-version 1.5.0
api-break --repo ../mylib --old-ref v1.4.0 --new-ref main --path src --old-version 1.4.0 --new-version 1.5.0
```

- `--old-ref` and `--new-ref` replace `--old` and `--new`; you can mix them (for example `--old-ref v1.4.0 --new src` to compare a tag with your working tree).
- `--repo` is the repository (default `.`); `--path` is the folder inside it that holds the package (default the repository root).
- Each ref is exported with `git archive` into a temporary folder that is deleted afterwards. Only committed content is read; the working tree, index, and refs are not changed. Git must be installed.
- Only regular files and folders are unpacked. Symbolic links and other special entries in the ref are skipped (they are not needed to read source, and a link could point outside the temporary folder), so a module that is itself a symbolic link is not seen.
- `git archive` honours the ref's `.gitattributes`: a file marked `export-ignore` is left out and would be reported as removed.
- An unknown ref, a `--path` that does not exist at the ref or points outside the repository, or a folder that is not a repository exits 2.

Demo, from the project folder:

```bash
api-break --old examples/old --new examples/new --old-version 1.4.0 --new-version 1.5.0   # examples/expected-report.md: too small, exit 1
api-break --old examples/old --new examples/new --old-version 1.4.0 --new-version 2.0.0   # the same changes with a major bump: ok, exit 0
```

## What counts as breaking

| Change | Breaking? |
| --- | --- |
| A public function, class, or method is removed | yes |
| A parameter is removed or renamed (it shows as removed, plus an added parameter) | yes |
| A positional-only parameter (before `/`) is renamed | no (positional-only parameters are matched by position; removing one is breaking) |
| `*args` or `**kwargs` is renamed | no (matched by kind; removing one is breaking) |
| A new parameter is required | yes |
| An optional parameter becomes required | yes |
| A parameter's default changes | yes (behaviour may change) |
| A positional parameter moves, or becomes keyword-only | yes |
| A parameter becomes positional-only | yes |
| A property becomes a method, or a method becomes a property | yes |
| A property's setter or deleter is removed | yes |
| A property's setter or deleter is added | no |
| A new optional parameter is added | no |
| A public function, class, or method is added | no |

Public means: a function or class defined at the top level of a module and listed in that module's `__all__` when it defines one; otherwise any such name that does not start with an underscore. Names are reported under the module that defines them (`pkg.client.connect`), not under a package that re-exports them. For a class, the constructor is judged by its `__init__`, and its public methods (`def` and `async def`; `__all__` does not apply to methods) are judged separately. A method decorated with `@property` or `@cached_property` is recorded as a property, with the setter and deleter it defines in the same class, not as a method. Files under folders named `tests`, `test`, `build`, or `dist`, or under a folder whose name starts with `.`, are skipped.

## The version check

- A breaking change needs a major bump, or a minor bump while the major version is 0.
- An added public name needs at least a minor bump.
- A change to documentation only, or no change, needs a patch bump at most.

The check is against the versions you give with `--old-version` and `--new-version`. They must be valid versions.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | The bump is large enough for the changes. |
| 1 | The changes need a larger bump than the one given. The report explains which. |
| 2 | A folder is missing, a version is not valid, a source file cannot be read, decoded, or parsed, or a Git ref cannot be exported. |

Source files are decoded the way Python decodes them: UTF-8, unless the file starts with a byte-order mark or declares another encoding on its first or second line (`# -*- coding: latin-1 -*-`). A file that is not valid in its encoding exits 2 with the file name.

## Limits

- A renamed parameter is reported as removed plus added. The tool does not guess the rename.
- Default values are compared as source text. `1` and `1.0` count as a change.
- Only top-level functions and classes, and their public methods, are checked. Nested classes and dynamically built names are not.
- A class's constructor is read from its own `__init__` only. A dataclass's generated `__init__`, or one inherited from a base class, is not seen, so changing a dataclass field is not reported.
- `__all__` is read only when it is a literal list or tuple of strings (`__all__ = [...]`, `__all__: list[str] = [...]`, and `__all__ += [...]`); one built any other way is ignored and the underscore rule applies.
- `@staticmethod` and `@classmethod` are compared like other methods, with their own parameter lists, so turning an instance method into a static method shows `self` as removed.
- Re-exports are not followed. Moving a definition from `lib/impl.py` to `lib/other.py` while `lib/__init__.py` keeps re-exporting it is reported as `lib.impl.helper: removed` (breaking) and `lib.other.helper: added`, although `lib.helper` still works. Dropping a re-export from a package's `__init__.py` (so `lib.helper` stops working) is not reported at all.
- The check does not see changes in behaviour, only in the signature and the defaults.

## Non-goals

- Importing the package, or running its tests.
- Judging whether a change is wise.

## Development

```bash
pip install -e ".[dev]"
pytest -q
ruff check src tests
```

See [validation.md](validation.md) for the executed evidence, [issues.md](issues.md) for known defects, and [backlog.md](backlog.md) for planned work.
