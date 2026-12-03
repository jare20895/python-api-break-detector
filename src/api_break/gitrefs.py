"""Export a Git ref's tree to a temporary folder with `git archive`, so two refs can be compared directly.

Only `git archive` is run (read-only); the working tree, index, and refs are not touched.
"""

from __future__ import annotations

import io
import subprocess
import tarfile
from pathlib import Path, PurePosixPath


class GitRefError(ValueError):
    """Raised when a ref cannot be exported (git missing, not a repository, unknown ref or path)."""


def _source_members(archive: tarfile.TarFile, ref: str) -> list[tarfile.TarInfo]:
    """Keep regular files and folders with safe relative names. Links and special files are skipped: they are not
    needed to read source, and a link could point outside the destination."""
    members = []
    for member in archive.getmembers():
        if not (member.isfile() or member.isdir()):
            continue
        name = PurePosixPath(member.name)
        if name.is_absolute() or ".." in name.parts:
            raise GitRefError(f"unsafe path in git archive of {ref}: {member.name}")
        members.append(member)
    return members


def export_ref(repo: Path, ref: str, dest: Path, subdir: str = ".") -> Path:
    """Write the files of `ref` (limited to `subdir`) under `dest` and return the folder that holds `subdir`."""
    if ref.startswith("-"):
        raise GitRefError(f"not a valid ref: {ref}")
    sub = PurePosixPath(subdir)
    if sub.is_absolute() or ".." in sub.parts:
        raise GitRefError(f"--path must be a relative path inside the repository: {subdir}")
    command = ["git", "-C", str(repo), "archive", "--format=tar", f"{ref}^{{tree}}"]
    if str(sub) != ".":
        command += ["--", str(sub)]
    try:
        result = subprocess.run(command, capture_output=True, check=False)
    except FileNotFoundError as exc:
        raise GitRefError("git is not installed or not on PATH") from exc
    if result.returncode != 0:
        message = result.stderr.decode("utf-8", "replace").strip().splitlines()
        raise GitRefError(f"git archive {ref} failed: {message[-1] if message else 'unknown error'}")
    try:
        with tarfile.open(fileobj=io.BytesIO(result.stdout)) as archive:
            members = _source_members(archive, ref)
            if hasattr(tarfile, "data_filter"):
                archive.extractall(dest, members=members, filter="data")
            else:  # Python 3.11.0 to 3.11.3 have no extraction filters; _source_members does the checking
                archive.extractall(dest, members=members)
    except tarfile.TarError as exc:
        raise GitRefError(f"cannot unpack git archive of {ref}: {exc}") from exc
    folder = dest / sub
    if not folder.is_dir():
        raise GitRefError(f"{subdir} is not a folder at {ref}")
    return folder
