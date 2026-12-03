# Issues

- [ ] A renamed parameter is reported as removed plus added.
- [ ] Defaults are compared as text, so `1` and `1.0` are a change.
- [ ] Nested classes and dynamically generated names are not checked.
- [ ] A method's `self` is part of its parameter list in the comparison; it is the same on both sides, so it does not cause a change. Turning an instance method into a `@staticmethod` therefore reports `parameter 'self' removed or renamed`, although `obj.method(x)` still works.
- [ ] A class's constructor is read only from its own `__init__`. A dataclass's generated `__init__`, or one inherited from a base class, is not seen, so adding a required dataclass field is not reported.
- [ ] Re-exports are not followed. Names are keyed by the defining module, so moving `helper` from `lib/impl.py` to `lib/other.py` while `lib/__init__.py` keeps `from ... import helper` and `__all__ = ["helper"]` reports `lib.impl.helper: removed` (breaking, exit 1) although `lib.helper` is unchanged. The reverse also happens: changing `lib/__init__.py` to `__all__ = []` (so `lib.helper` is no longer exported) reports `No public API changes.`, exit 0.
- [ ] Git refs are exported with `git archive`, which honours the ref's `.gitattributes`. A source file marked `export-ignore` is left out of the export and reported as removed. Symbolic links in a ref are skipped, so a module that is a symbolic link is not seen either (folder comparisons do follow file links).
