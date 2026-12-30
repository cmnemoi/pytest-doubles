"""Finds which test files define the heirs of a class, without running them."""

import ast
import functools
import importlib
import sys
from collections import defaultdict
from pathlib import Path


def import_heirs_of(name: str, roots: tuple[Path, ...]) -> None:
    """Import only the files where a class inherits, directly or not, from a class of this name."""
    heirs = _heirs_by_parent(roots)
    pending, seen = [name], set[str]()
    while pending:
        parent = pending.pop()
        if parent not in seen:
            seen.add(parent)
            for heir, file in heirs[parent]:
                _import_file(file)
                pending.append(heir)


def import_lookalikes_of(members: set[str], roots: tuple[Path, ...]) -> None:
    """Import the files where a class defines a method with one of these names."""
    for file in _double_files(roots):
        classes = [node for node in ast.walk(_parse(file)) if isinstance(node, ast.ClassDef)]
        if any(getattr(statement, "name", None) in members for node in classes for statement in node.body):
            _import_file(file)


@functools.cache
def holds_tests(file: Path) -> bool:
    """Whether a file defines tests. Its name is not enough: `test_doubles.py` may only hold doubles."""
    nodes = ast.walk(_parse(file))
    functions = [node for node in nodes if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)]
    return any(function.name.startswith("test") for function in functions)


@functools.cache
def _heirs_by_parent(roots: tuple[Path, ...]) -> defaultdict[str, list[tuple[str, Path]]]:
    heirs: defaultdict[str, list[tuple[str, Path]]] = defaultdict(list)
    for file in _double_files(roots):
        for heir, parent in _inheritances_in(_parse(file)):
            heirs[parent].append((heir, file))
    return heirs


@functools.cache
def _double_files(roots: tuple[Path, ...]) -> list[Path]:
    files = [file for root in roots for file in sorted(root.rglob("*.py"))]
    return [file for file in files if file.name != "conftest.py" and not holds_tests(file)]


def _inheritances_in(tree: ast.Module) -> list[tuple[str, str]]:
    nodes = list(ast.walk(tree))
    imports = [alias for node in nodes if isinstance(node, ast.ImportFrom) for alias in node.names]
    real_names = {alias.asname: alias.name for alias in imports if alias.asname}
    bases = [(node.name, _name_of(base)) for node in nodes if isinstance(node, ast.ClassDef) for base in node.bases]
    return [(heir, real_names.get(parent, parent)) for heir, parent in bases if parent]


def _name_of(base: ast.expr) -> str | None:
    match base:
        case ast.Subscript():
            return _name_of(base.value)
        case ast.Attribute():
            return base.attr
        case ast.Name():
            return base.id
    return None


@functools.cache
def _parse(file: Path) -> ast.Module:
    return ast.parse(file.read_text(encoding="utf-8"))


def _import_file(file: Path) -> None:
    loaded = {getattr(module, "__file__", None) for module in list(sys.modules.values())}
    if str(file) in loaded:
        return
    top = file.parent
    while (top / "__init__.py").exists():
        top = top.parent
    if str(top) not in sys.path:
        sys.path.insert(0, str(top))
    parts = file.relative_to(top).with_suffix("").parts
    importlib.import_module(".".join(part for part in parts if part != "__init__"))
