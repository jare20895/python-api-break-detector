"""Public API extraction with ast, and breaking-change detection. Source is parsed, never imported."""

from __future__ import annotations

import ast
import io
import tokenize
from dataclasses import dataclass
from pathlib import Path

PROPERTY_DECORATORS = {"property", "cached_property"}


@dataclass(frozen=True)
class Param:
    name: str
    position: int | None  # None for keyword-only, *args/**kwargs, and property accessors
    # "positional_only", "positional", "keyword", "var_positional", "var_keyword",
    # or "property" for the getter/setter/deleter entries of a property
    kind: str
    required: bool
    default: str | None


@dataclass(frozen=True)
class Change:
    severity: str  # "breaking" or "compatible"
    name: str
    message: str


class SourceError(ValueError):
    """A source file cannot be read, decoded, or parsed."""

    def __init__(self, file: Path, reason: str) -> None:
        super().__init__(f"{file}: {reason}")
        self.file = file
        self.reason = reason


def module_name(root: Path, file: Path) -> str:
    parts = list(file.relative_to(root).with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def parse_source(file: Path) -> ast.Module:
    """Parse a file the way Python reads source: UTF-8 unless a BOM or a PEP 263 coding line says otherwise."""
    try:
        data = file.read_bytes()
    except OSError as exc:
        raise SourceError(file, f"cannot read the file ({exc.strerror or exc})") from exc
    try:
        encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
    except SyntaxError as exc:
        reason = exc.msg
        if reason.startswith("invalid or missing encoding declaration"):
            reason = "not valid UTF-8 in the first two lines, and no other encoding is declared"
        raise SourceError(file, reason) from exc
    try:
        text = data.decode(encoding)
    except UnicodeDecodeError as exc:
        line = data[: exc.start].count(b"\n") + 1
        raise SourceError(file, f"not valid {encoding} at line {line}") from exc
    try:
        return ast.parse(text, filename=str(file))
    except SyntaxError as exc:
        where = f" at line {exc.lineno}" if exc.lineno else ""
        raise SourceError(file, f"{exc.msg}{where}") from exc
    except ValueError as exc:  # null bytes raise ValueError on Python 3.11, SyntaxError on 3.12+
        raise SourceError(file, str(exc)) from exc


def _params(args: ast.arguments) -> tuple[Param, ...]:
    out: list[Param] = []
    positional = [(a, "positional_only") for a in args.posonlyargs] + [(a, "positional") for a in args.args]
    defaults = [None] * (len(positional) - len(args.defaults)) + [ast.unparse(d) for d in args.defaults]
    for index, ((arg, kind), default) in enumerate(zip(positional, defaults, strict=True)):
        out.append(Param(arg.arg, index, kind, default is None, default))
    if args.vararg:
        out.append(Param(args.vararg.arg, None, "var_positional", False, None))
    for arg, default in zip(args.kwonlyargs, args.kw_defaults, strict=True):
        text = ast.unparse(default) if default is not None else None
        out.append(Param(arg.arg, None, "keyword", default is None, text))
    if args.kwarg:
        out.append(Param(args.kwarg.arg, None, "var_keyword", False, None))
    return tuple(out)


def _string_list(node: ast.expr | None) -> list[str] | None:
    if isinstance(node, (ast.List, ast.Tuple)):
        return [e.value for e in node.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
    return None


def _assigns_all(node: ast.stmt) -> bool:
    if isinstance(node, ast.Assign):
        return any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets)
    if isinstance(node, (ast.AnnAssign, ast.AugAssign)):
        return isinstance(node.target, ast.Name) and node.target.id == "__all__"
    return False


def _public_names(tree: ast.Module) -> set[str] | None:
    """The names in a literal `__all__` (`=`, annotated `: list[str] =`, and `+=` are understood), or None."""
    names: set[str] | None = None
    for node in tree.body:
        if not _assigns_all(node):
            continue
        value = _string_list(node.value)
        if value is None:
            continue
        if isinstance(node, ast.AugAssign):
            if isinstance(node.op, ast.Add) and names is not None:
                names |= set(value)
        else:
            names = set(value)
    return names


def _decorator_name(node: ast.expr) -> str | None:
    if isinstance(node, ast.Call):
        node = node.func
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _accessor(member: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[str, str] | None:
    """For `@name.setter` / `@name.deleter` / `@name.getter`, return (name, accessor)."""
    for decorator in member.decorator_list:
        if (
            isinstance(decorator, ast.Attribute)
            and isinstance(decorator.value, ast.Name)
            and decorator.attr in {"setter", "deleter", "getter"}
        ):
            return decorator.value.id, decorator.attr
    return None


def _property_entry(accessors: list[str]) -> tuple[Param, ...]:
    return tuple(Param(a, None, "property", False, None) for a in accessors)


def _class_members(qual: str, node: ast.ClassDef, api: dict[str, tuple[Param, ...]]) -> None:
    properties: dict[str, list[str]] = {}
    for member in node.body:
        if not isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        accessor = _accessor(member)
        if accessor is not None:
            prop, kind = accessor
            if prop in properties and kind != "getter" and kind not in properties[prop]:
                properties[prop].append(kind)
                api[f"{qual}.{prop}"] = _property_entry(properties[prop])
            continue
        if member.name.startswith("_"):
            continue
        if any(_decorator_name(d) in PROPERTY_DECORATORS for d in member.decorator_list):
            properties[member.name] = ["getter"]
            api[f"{qual}.{member.name}"] = _property_entry(properties[member.name])
        else:
            properties.pop(member.name, None)
            api[f"{qual}.{member.name}"] = _params(member.args)


def extract(root: Path) -> dict[str, tuple[Param, ...]]:
    """Map each public qualified name to its parameters. Classes map to their __init__ parameters.

    Raises SourceError for a file that cannot be read, decoded, or parsed.
    """
    api: dict[str, tuple[Param, ...]] = {}
    for file in sorted(root.rglob("*.py")):
        if any(
            part.startswith(".") or part in {"tests", "test", "build", "dist"} for part in file.relative_to(root).parts
        ):
            continue
        tree = parse_source(file)
        module = module_name(root, file)
        allowed = _public_names(tree)
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = node.name
                if allowed is not None and name not in allowed:
                    continue
                if allowed is None and name.startswith("_"):
                    continue
                qual = f"{module}.{name}" if module else name
                if isinstance(node, ast.ClassDef):
                    init = next((n for n in node.body if isinstance(n, ast.FunctionDef) and n.name == "__init__"), None)
                    api[qual] = _params(init.args)[1:] if init else ()
                    _class_members(qual, node, api)
                else:
                    api[qual] = _params(node.args)
    return api


def _is_property(params: tuple[Param, ...]) -> bool:
    return any(p.kind == "property" for p in params)


def _compare_properties(name: str, old: tuple[Param, ...], new: tuple[Param, ...]) -> list[Change]:
    old_is, new_is = _is_property(old), _is_property(new)
    if old_is and not new_is:
        return [Change("breaking", name, "changed from a property to a method")]
    if new_is and not old_is:
        return [Change("breaking", name, "changed from a method to a property")]
    old_acc, new_acc = {p.name for p in old}, {p.name for p in new}
    changes = [
        Change("breaking", name, f"property {a} removed") for a in ("setter", "deleter") if a in old_acc - new_acc
    ]
    changes += [
        Change("compatible", name, f"property {a} added") for a in ("setter", "deleter") if a in new_acc - old_acc
    ]
    return changes


def _match(old: tuple[Param, ...], new: tuple[Param, ...]) -> dict[int, int]:
    """Pair old parameters with new ones (indexes into each tuple).

    Positional-only parameters are matched by position and *args/**kwargs by kind, since callers cannot use their
    names; every other parameter is matched by name.
    """
    pairs: dict[int, int] = {}
    used: set[int] = set()
    for i, p in enumerate(old):
        for j, q in enumerate(new):
            if j in used:
                continue
            by_position = p.kind == "positional_only" and q.position == p.position
            by_kind = p.kind in {"var_positional", "var_keyword"} and q.kind == p.kind
            if by_position or by_kind:
                pairs[i] = j
                used.add(j)
                break
    for i, p in enumerate(old):
        if i in pairs or p.kind not in {"positional", "keyword"}:
            continue
        for j, q in enumerate(new):
            if j not in used and q.name == p.name and q.kind in {"positional_only", "positional", "keyword"}:
                pairs[i] = j
                used.add(j)
                break
    return pairs


def _compare_params(name: str, old: tuple[Param, ...], new: tuple[Param, ...]) -> list[Change]:
    changes: list[Change] = []
    pairs = _match(old, new)
    for i, p in enumerate(old):
        if i not in pairs:
            label = "positional-only parameter" if p.kind == "positional_only" else "parameter"
            suffix = "removed" if p.kind == "positional_only" else "removed or renamed"
            changes.append(Change("breaking", name, f"{label} {p.name!r} {suffix}"))
            continue
        q = new[pairs[i]]
        if p.required is False and q.required:
            changes.append(Change("breaking", name, f"parameter {p.name!r} is now required"))
        if p.default != q.default and not (p.required or q.required):
            changes.append(
                Change("breaking", name, f"parameter {p.name!r} default changed from {p.default} to {q.default}")
            )
        if p.position is not None and q.position is None:
            changes.append(Change("breaking", name, f"parameter {p.name!r} became keyword-only"))
        elif p.position is not None and q.position != p.position:
            changes.append(
                Change("breaking", name, f"positional parameter {p.name!r} moved from {p.position} to {q.position}")
            )
        if p.kind in {"positional", "keyword"} and q.kind == "positional_only":
            changes.append(Change("breaking", name, f"parameter {p.name!r} became positional-only"))
    matched = set(pairs.values())
    for j, q in enumerate(new):
        if j not in matched:
            if q.required:
                changes.append(Change("breaking", name, f"new required parameter {q.name!r}"))
            else:
                changes.append(Change("compatible", name, f"new optional parameter {q.name!r}"))
    return changes


def compare(old: dict[str, tuple[Param, ...]], new: dict[str, tuple[Param, ...]]) -> list[Change]:
    changes: list[Change] = []
    for name in sorted(old):
        if name not in new:
            changes.append(Change("breaking", name, "removed"))
        elif _is_property(old[name]) or _is_property(new[name]):
            changes += _compare_properties(name, old[name], new[name])
        else:
            changes += _compare_params(name, old[name], new[name])
    for name in sorted(set(new) - set(old)):
        changes.append(Change("compatible", name, "added"))
    return changes
