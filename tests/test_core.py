from __future__ import annotations

import itertools
from pathlib import Path

from packaging.version import Version

from api_break.core import compare, extract
from api_break.verdict import verdict

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


_COUNT = itertools.count()


def package(tmp_path: Path, name: str, source: str) -> Path:
    root = tmp_path / f"{name}-{next(_COUNT)}"
    (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (root / "pkg" / "mod.py").write_text(source, encoding="utf-8")
    return root


def changes(tmp_path: Path, old_src: str, new_src: str) -> list[tuple[str, str]]:
    found = compare(extract(package(tmp_path, "old", old_src)), extract(package(tmp_path, "new", new_src)))
    return [(c.severity, c.message) for c in found]


def test_a_removed_function_is_breaking(tmp_path: Path) -> None:
    assert changes(tmp_path, "def f(): pass\n", "") == [("breaking", "removed")]


def test_a_removed_parameter_is_breaking(tmp_path: Path) -> None:
    found = changes(tmp_path, "def f(a, b=1): pass\n", "def f(a): pass\n")
    assert found == [("breaking", "parameter 'b' removed or renamed")]


def test_a_new_required_parameter_is_breaking_and_a_new_optional_one_is_not(tmp_path: Path) -> None:
    assert changes(tmp_path, "def f(a): pass\n", "def f(a, b): pass\n") == [("breaking", "new required parameter 'b'")]
    assert changes(tmp_path, "def f(a): pass\n", "def f(a, b=2): pass\n") == [
        ("compatible", "new optional parameter 'b'")
    ]


def test_an_optional_parameter_that_becomes_required_is_breaking(tmp_path: Path) -> None:
    assert changes(tmp_path, "def f(a=1): pass\n", "def f(a): pass\n") == [
        ("breaking", "parameter 'a' is now required")
    ]


def test_a_changed_default_is_breaking(tmp_path: Path) -> None:
    assert changes(tmp_path, "def f(a=1): pass\n", "def f(a=2): pass\n") == [
        ("breaking", "parameter 'a' default changed from 1 to 2")
    ]


def test_private_names_are_not_public_and_all_narrows_the_api(tmp_path: Path) -> None:
    old = "__all__ = ['f']\ndef f(): pass\ndef g(): pass\ndef _h(): pass\n"
    new = "__all__ = ['f']\ndef f(): pass\n"
    assert changes(tmp_path, old, new) == []


def test_a_class_is_judged_by_its_init_and_public_methods(tmp_path: Path) -> None:
    old = "class C:\n    def __init__(self, x): pass\n    def run(self, n=1): pass\n    def _hidden(self): pass\n"
    new = "class C:\n    def __init__(self, x): pass\n    def run(self, n=2): pass\n"
    assert changes(tmp_path, old, new) == [("breaking", "parameter 'n' default changed from 1 to 2")]


def test_the_example_packages_find_the_expected_changes() -> None:
    found = compare(extract(EXAMPLES / "old"), extract(EXAMPLES / "new"))
    assert sorted(c.message for c in found if c.severity == "breaking") == sorted(
        [
            "parameter 'timeout' default changed from 30 to 10",
            "parameter 'retries' became keyword-only",
            "parameter 'secure' default changed from False to True",
        ]
    )


def test_before_one_a_breaking_change_needs_a_minor_bump() -> None:
    breaking = [type("C", (), {"severity": "breaking", "name": "x", "message": "m"})()]
    ok, _ = verdict(breaking, Version("0.4.0"), Version("0.5.0"))
    assert ok
    ok, _ = verdict(breaking, Version("0.4.0"), Version("0.4.1"))
    assert not ok


def test_from_one_on_a_breaking_change_needs_a_major_bump() -> None:
    breaking = [type("C", (), {"severity": "breaking", "name": "x", "message": "m"})()]
    assert not verdict(breaking, Version("1.4.0"), Version("1.5.0"))[0]
    assert verdict(breaking, Version("1.4.0"), Version("2.0.0"))[0]


def test_no_changes_needs_no_bump() -> None:
    assert verdict([], Version("1.0.0"), Version("1.0.0")) == (True, "No public API changes.")


def test_async_methods_in_a_class_are_checked(tmp_path: Path) -> None:
    old = "class C:\n    async def fetch(self, url, timeout=30): pass\n    async def gone(self): pass\n"
    new = "class C:\n    async def fetch(self, url, timeout=10): pass\n"
    assert changes(tmp_path, old, new) == [
        ("breaking", "parameter 'timeout' default changed from 30 to 10"),
        ("breaking", "removed"),
    ]


def test_a_property_is_not_compared_as_a_method(tmp_path: Path) -> None:
    old = (
        "class C:\n"
        "    @property\n    def name(self): pass\n"
        "    @property\n    def size(self): pass\n"
        "    @size.setter\n    def size(self, value): pass\n"
        "    @property\n    def kept(self): pass\n"
        "    @kept.setter\n    def kept(self, value): pass\n"
    )
    new = (
        "class C:\n"
        "    def name(self): pass\n"
        "    @property\n    def size(self): pass\n"
        "    @property\n    def kept(self): pass\n"
        "    @kept.setter\n    def kept(self, v): pass\n"
        "    @kept.deleter\n    def kept(self): pass\n"
    )
    assert changes(tmp_path, old, new) == [
        ("compatible", "property deleter added"),
        ("breaking", "changed from a property to a method"),
        ("breaking", "property setter removed"),
    ]
    assert changes(tmp_path, "class C:\n    @property\n    def p(self): pass\n", "class C:\n    pass\n") == [
        ("breaking", "removed")
    ]
    cached = "import functools\nclass C:\n    @functools.cached_property\n    def p(self): pass\n"
    assert changes(tmp_path, cached, "class C:\n    def p(self): pass\n") == [
        ("breaking", "changed from a property to a method")
    ]


def test_positional_only_parameters_are_matched_by_position(tmp_path: Path) -> None:
    assert changes(tmp_path, "def f(a, /, b=1): pass\n", "def f(value, /, b=1): pass\n") == []
    assert changes(tmp_path, "def f(a, /, b=1): pass\n", "def f(a, b=1): pass\n") == []
    assert changes(tmp_path, "def f(a, b, /): pass\n", "def f(a, /): pass\n") == [
        ("breaking", "positional-only parameter 'b' removed")
    ]
    assert changes(tmp_path, "def f(a, /): pass\n", "def f(a=1, /): pass\n") == []


def test_a_parameter_that_becomes_positional_only_is_breaking(tmp_path: Path) -> None:
    assert changes(tmp_path, "def f(a, b): pass\n", "def f(a, b, /): pass\n") == [
        ("breaking", "parameter 'a' became positional-only"),
        ("breaking", "parameter 'b' became positional-only"),
    ]


def test_renaming_star_args_or_star_star_kwargs_is_not_a_change(tmp_path: Path) -> None:
    assert changes(tmp_path, "def f(*args, **kwargs): pass\n", "def f(*items, **options): pass\n") == []
    assert changes(tmp_path, "def f(*args): pass\n", "def f(): pass\n") == [
        ("breaking", "parameter 'args' removed or renamed")
    ]


def test_annotated_and_extended_all_are_understood(tmp_path: Path) -> None:
    old = "__all__: list[str] = ['f']\ndef f(): pass\ndef g(): pass\n"
    assert changes(tmp_path, old, "__all__: list[str] = ['f']\ndef f(): pass\n") == []
    old = "__all__ = ['f']\n__all__ += ['g']\ndef f(): pass\ndef g(): pass\n"
    assert changes(tmp_path, old, "__all__ = ['f']\n__all__ += ['g']\ndef f(): pass\n") == [("breaking", "removed")]


def test_source_is_decoded_like_python_does(tmp_path: Path) -> None:
    old = package(tmp_path, "old", "def f(a): pass\n")
    bom = package(tmp_path, "bom", "")
    (bom / "pkg" / "mod.py").write_bytes(b"\xef\xbb\xbfdef f(a): pass\n")
    latin = package(tmp_path, "latin", "")
    (latin / "pkg" / "mod.py").write_bytes(b'# -*- coding: latin-1 -*-\n"""caf\xe9"""\ndef f(a): pass\n')
    assert compare(extract(old), extract(bom)) == []
    assert compare(extract(old), extract(latin)) == []
