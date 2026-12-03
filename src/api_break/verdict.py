"""Check that the version bump matches the changes. Before 1.0, a breaking change needs a minor bump."""

from __future__ import annotations

from packaging.version import Version

from .core import Change


def required_bump(changes: list[Change], old: Version) -> str:
    if any(c.severity == "breaking" for c in changes):
        return "minor" if old.major == 0 else "major"
    if any(c.severity == "compatible" for c in changes):
        return "minor"
    return "patch"


def bump_satisfies(required: str, old: Version, new: Version) -> bool:
    if required == "major":
        return new.major > old.major
    if required == "minor":
        return new.major > old.major or (new.major == old.major and new.minor > old.minor)
    return new > old or new == old


def verdict(changes: list[Change], old: Version, new: Version) -> tuple[bool, str]:
    required = required_bump(changes, old)
    if not changes:
        return True, "No public API changes."
    if bump_satisfies(required, old, new):
        return True, f"A {required} bump is enough for these changes."
    return False, f"These changes need a {required} bump; {old} to {new} is too small."
