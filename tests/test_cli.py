from __future__ import annotations

import io
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest

from api_break.cli import main
from api_break.gitrefs import GitRefError, _source_members

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def test_the_example_report_matches_its_golden_and_exits_one(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(
        [
            "--old",
            str(EXAMPLES / "old"),
            "--new",
            str(EXAMPLES / "new"),
            "--old-version",
            "1.4.0",
            "--new-version",
            "1.5.0",
        ]
    )
    assert code == 1
    assert capsys.readouterr().out == (EXAMPLES / "expected-report.md").read_text(encoding="utf-8")


def test_a_major_bump_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    assert (
        main(
            [
                "--old",
                str(EXAMPLES / "old"),
                "--new",
                str(EXAMPLES / "new"),
                "--old-version",
                "1.4.0",
                "--new-version",
                "2.0.0",
            ]
        )
        == 0
    )
    assert "Verdict: ok" in capsys.readouterr().out


def test_an_unparseable_version_exits_two(capsys: pytest.CaptureFixture[str]) -> None:
    assert (
        main(
            [
                "--old",
                str(EXAMPLES / "old"),
                "--new",
                str(EXAMPLES / "new"),
                "--old-version",
                "one",
                "--new-version",
                "2",
            ]
        )
        == 2
    )
    assert "Invalid version" in capsys.readouterr().err


def test_a_source_file_that_does_not_parse_exits_two(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "bad.py").write_text("def f(:\n", encoding="utf-8")
    assert (
        main(
            ["--old", str(tmp_path), "--new", str(EXAMPLES / "new"), "--old-version", "1.0.0", "--new-version", "1.0.1"]
        )
        == 2
    )
    assert "cannot parse" in capsys.readouterr().err


def test_a_missing_directory_exits_two(capsys: pytest.CaptureFixture[str]) -> None:
    assert (
        main(
            [
                "--old",
                str(EXAMPLES / "nope"),
                "--new",
                str(EXAMPLES / "new"),
                "--old-version",
                "1.0.0",
                "--new-version",
                "1.0.1",
            ]
        )
        == 2
    )
    assert "is not a directory" in capsys.readouterr().err


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=Test", "-c", "user.email=test@example.invalid", *args],
        check=True,
        capture_output=True,
    )


@pytest.fixture
def example_repo(tmp_path: Path) -> Path:
    """A throwaway repository with the old example tagged v1.4.0 and the new example on the next commit, under src/."""
    if shutil.which("git") is None:
        pytest.skip("git is not installed")
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    shutil.copytree(EXAMPLES / "old", repo / "src")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "1.4.0")
    _git(repo, "tag", "v1.4.0")
    shutil.rmtree(repo / "src")
    shutil.copytree(EXAMPLES / "new", repo / "src")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "1.5.0")
    (repo / "src" / "pkg" / "client.py").write_text(
        "this is an uncommitted edit that must be ignored(\n", encoding="utf-8"
    )
    return repo


def test_git_refs_give_the_same_report_as_folders(example_repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = ["--repo", str(example_repo), "--path", "src", "--old-ref", "v1.4.0", "--new-ref", "HEAD"]
    code = main([*args, "--old-version", "1.4.0", "--new-version", "1.5.0"])
    assert code == 1
    assert capsys.readouterr().out == (EXAMPLES / "expected-report.md").read_text(encoding="utf-8")


def test_a_ref_can_be_mixed_with_a_folder(example_repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = ["--repo", str(example_repo), "--path", "src", "--old-ref", "v1.4.0", "--new", str(EXAMPLES / "new")]
    assert main([*args, "--old-version", "1.4.0", "--new-version", "2.0.0"]) == 0
    assert "Verdict: ok" in capsys.readouterr().out


def test_an_unknown_ref_exits_two(example_repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = ["--repo", str(example_repo), "--old-ref", "v9.9.9", "--new-ref", "HEAD"]
    assert main([*args, "--old-version", "1.0.0", "--new-version", "1.0.1"]) == 2
    assert "git archive v9.9.9 failed" in capsys.readouterr().err


def test_a_path_missing_at_the_ref_exits_two(example_repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = ["--repo", str(example_repo), "--path", "lib", "--old-ref", "v1.4.0", "--new-ref", "HEAD"]
    assert main([*args, "--old-version", "1.0.0", "--new-version", "1.0.1"]) == 2
    assert "failed" in capsys.readouterr().err


def test_a_path_outside_the_repository_is_refused(example_repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = ["--repo", str(example_repo), "--path", "../x", "--old-ref", "v1.4.0", "--new-ref", "HEAD"]
    assert main([*args, "--old-version", "1.0.0", "--new-version", "1.0.1"]) == 2
    assert "relative path inside the repository" in capsys.readouterr().err


def test_old_and_old_ref_together_are_refused(capsys: pytest.CaptureFixture[str]) -> None:
    args = ["--old", str(EXAMPLES / "old"), "--old-ref", "HEAD", "--new", str(EXAMPLES / "new")]
    assert main([*args, "--old-version", "1.0.0", "--new-version", "1.0.1"]) == 2
    assert "either --old or --old-ref" in capsys.readouterr().err


def test_a_folder_that_is_not_a_repository_exits_two(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    if shutil.which("git") is None:
        pytest.skip("git is not installed")
    args = ["--repo", str(tmp_path), "--old-ref", "HEAD~1", "--new-ref", "HEAD"]
    assert main([*args, "--old-version", "1.0.0", "--new-version", "1.0.1"]) == 2
    assert "git archive HEAD~1 failed" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("source", "reason"),
    [
        (b"# caf\xe9\ndef f(a):\n    return a\n", "not valid UTF-8 in the first two lines"),
        (b"def f(a):\n    return a\nx = 'caf\xe9'\n", "not valid utf-8 at line 3"),
        (b"def f(a):\x00\n", "null bytes"),
    ],
)
def test_a_source_file_that_cannot_be_decoded_exits_two(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], source: bytes, reason: str
) -> None:
    (tmp_path / "pkg").mkdir()
    bad = tmp_path / "pkg" / "__init__.py"
    bad.write_bytes(source)
    code = main(
        ["--old", str(EXAMPLES / "old"), "--new", str(tmp_path), "--old-version", "1.0.0", "--new-version", "2.0.0"]
    )
    assert code == 2
    err = capsys.readouterr().err
    assert f"cannot parse {bad}" in err
    assert reason in err


def test_links_in_a_ref_are_skipped_not_fatal(example_repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _git(example_repo, "checkout", "-q", "--", ".")
    (example_repo / "src" / "absolute").symlink_to("/etc/hostname")
    (example_repo / "src" / "outside").symlink_to("../../outside")
    _git(example_repo, "add", "-A")
    _git(example_repo, "commit", "-q", "-m", "links")
    args = ["--repo", str(example_repo), "--path", "src", "--old-ref", "v1.4.0", "--new-ref", "HEAD"]
    assert main([*args, "--old-version", "1.4.0", "--new-version", "1.5.0"]) == 1
    assert capsys.readouterr().out == (EXAMPLES / "expected-report.md").read_text(encoding="utf-8")


@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_refs_work_without_tarfile_extraction_filters(
    example_repo: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Python 3.11.0 to 3.11.3 have no tarfile.data_filter; the export must not depend on it."""
    monkeypatch.delattr(tarfile, "data_filter", raising=False)
    (example_repo / "src" / "absolute").symlink_to("/etc/hostname")
    _git(example_repo, "add", "src/absolute")
    _git(example_repo, "commit", "-q", "-m", "link")
    args = ["--repo", str(example_repo), "--path", "src", "--old-ref", "v1.4.0", "--new-ref", "HEAD"]
    assert main([*args, "--old-version", "1.4.0", "--new-version", "1.5.0"]) == 1
    assert capsys.readouterr().out == (EXAMPLES / "expected-report.md").read_text(encoding="utf-8")


def test_an_archive_member_outside_the_destination_is_refused() -> None:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        info = tarfile.TarInfo("../evil.py")
        info.size = 0
        archive.addfile(info, io.BytesIO(b""))
    buffer.seek(0)
    with tarfile.open(fileobj=buffer) as archive, pytest.raises(GitRefError, match="unsafe path"):
        _source_members(archive, "HEAD")
