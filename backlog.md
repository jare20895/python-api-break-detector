# Backlog

- [ ] Detect parameter renames with a hint file.
- [ ] Check nested classes, and dataclass fields as constructor parameters.
- [ ] Follow re-exports: report names under the package path that `__init__.py` exports (`from .x import name`, `__all__`), so moved definitions are not false breaks and dropped re-exports are caught.
- [ ] JSON output and `--out FILE` (in the original plan's example usage; only Markdown on stdout is built).
- [ ] Compare defaults by value, not text.
- [ ] Publish and tag `v0.1.0` (deferred until the repository is published).
