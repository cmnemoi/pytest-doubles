"""Finds which test files define the heirs of a class, without running them.

A large project has thousands of test files: only those that mention the right name are parsed.
"""

import ast
import functools
import importlib
import re
import sys
from pathlib import Path

_TEST = re.compile(rb"^[ \t]*(async[ \t]+)?def[ \t]+test", re.MULTILINE)
_LONG_STRING_QUOTES = (b'"' * 3, b"'" * 3)


def import_heirs_of(name: str, roots: tuple[Path, ...]) -> None:
    """Import only the files where a class inherits, directly or not, from a class of this name."""
    pending, seen = [name], set[str]()
    while pending:
        parent = pending.pop()
        if parent not in seen:
            seen.add(parent)
            for file in _double_files_with([parent], roots):
                heirs = [heir for heir, base in _inheritances_in(_parse(file)) if base == parent]
                if heirs:
                    _import_file(file)
                    pending += heirs


def import_lookalikes_of(members: frozenset[str], roots: tuple[Path, ...]) -> None:
    """Import the files where a class defines a method with one of these names."""
    for file in _double_files_with([f"def {member}" for member in members], roots):
        classes = [node for node in ast.walk(_parse(file)) if isinstance(node, ast.ClassDef)]
        if any(getattr(statement, "name", None) in members for node in classes for statement in node.body):
            _import_file(file)


@functools.cache
def holds_tests(file: Path) -> bool:
    """Whether a file defines tests. Its name is not enough: `test_doubles.py` may only hold doubles."""
    source = file.read_bytes()
    first = _TEST.search(source)
    if first is None:
        return False
    return not _is_quoted(source, first.start()) or _defines_test(_parse(file))


def _is_quoted(source: bytes, position: int) -> bool:
    """Whether this position seems to be in a long string, such as the example of a docstring."""
    return any(source[:position].count(quotes) % 2 for quotes in _LONG_STRING_QUOTES)


def _defines_test(tree: ast.Module) -> bool:
    functions = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)]
    return any(function.name.startswith("test") for function in functions)


def _double_files_with(texts: list[str], roots: tuple[Path, ...]) -> list[Path]:
    searched = [text.encode() for text in texts]
    return [file for file, source in _double_files(roots).items() if any(text in source for text in searched)]


@functools.cache
def _double_files(roots: tuple[Path, ...]) -> dict[Path, bytes]:
    files = [file for root in roots for file in sorted(root.rglob("*.py"))]
    return {file: file.read_bytes() for file in files if file.name != "conftest.py" and not holds_tests(file)}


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
    try:
        return ast.parse(file.read_bytes())
    except (SyntaxError, ValueError):  # Some test suites hold broken files on purpose.
        return ast.Module([], [])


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
