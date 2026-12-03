"""Command-line entry point.

    api-break --old DIR --new DIR --old-version X --new-version Y
    api-break --old-ref REF --new-ref REF [--repo DIR] [--path SUBDIR] --old-version X --new-version Y

Exit: 0 the bump fits the changes, 1 the bump is too small, 2 invalid input.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from packaging.version import InvalidVersion, Version

from . import __version__
from .core import Change, SourceError, compare, extract
from .gitrefs import GitRefError, export_ref
from .verdict import verdict

EXIT_OK = 0
EXIT_TOO_SMALL = 1
EXIT_INVALID = 2


def render(old_v: Version, new_v: Version, changes: list[Change], ok: bool, reason: str) -> str:
    breaking = [c for c in changes if c.severity == "breaking"]
    compatible = [c for c in changes if c.severity == "compatible"]
    lines = [f"# API comparison: {old_v} to {new_v}", "", f"Verdict: {'ok' if ok else 'too small'}. {reason}", ""]
    lines += (
        ["## Breaking changes", ""] + [f"- {c.name}: {c.message}" for c in breaking] + ([] if breaking else ["- none"])
    )
    lines += (
        ["", "## Compatible changes", ""]
        + [f"- {c.name}: {c.message}" for c in compatible]
        + ([] if compatible else ["- none"])
    )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="api-break", description="Compare two versions of a package's public API.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--old", type=Path, help="source directory of the older version")
    parser.add_argument("--new", type=Path, help="source directory of the newer version")
    parser.add_argument("--old-ref", help="Git ref of the older version (instead of --old)")
    parser.add_argument("--new-ref", help="Git ref of the newer version (instead of --new)")
    parser.add_argument(
        "--repo", type=Path, default=Path("."), help="Git repository for --old-ref/--new-ref (default .)"
    )
    parser.add_argument(
        "--path", default=".", help="folder inside the repository that holds the package, e.g. src (default .)"
    )
    parser.add_argument("--old-version", required=True)
    parser.add_argument("--new-version", required=True)
    args = parser.parse_args(argv)
    if (args.old is None) == (args.old_ref is None) or (args.new is None) == (args.new_ref is None):
        print("api-break: give either --old or --old-ref, and either --new or --new-ref", file=sys.stderr)
        return EXIT_INVALID
    try:
        old_v, new_v = Version(args.old_version), Version(args.new_version)
    except InvalidVersion as exc:
        print(f"api-break: {exc}", file=sys.stderr)
        return EXIT_INVALID
    with tempfile.TemporaryDirectory(prefix="api-break-") as tmp:
        try:
            old_dir = args.old or export_ref(args.repo, args.old_ref, Path(tmp) / "old", args.path)
            new_dir = args.new or export_ref(args.repo, args.new_ref, Path(tmp) / "new", args.path)
        except GitRefError as exc:
            print(f"api-break: {exc}", file=sys.stderr)
            return EXIT_INVALID
        for folder in (old_dir, new_dir):
            if not folder.is_dir():
                print(f"api-break: {folder} is not a directory", file=sys.stderr)
                return EXIT_INVALID
        try:
            changes = compare(extract(old_dir), extract(new_dir))
        except SourceError as exc:
            print(f"api-break: cannot parse {exc.file}: {exc.reason}", file=sys.stderr)
            return EXIT_INVALID
    ok, reason = verdict(changes, old_v, new_v)
    sys.stdout.write(render(old_v, new_v, changes, ok, reason))
    return EXIT_OK if ok else EXIT_TOO_SMALL
