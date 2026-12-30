"""Reads annotations, even those whose names are only imported for type checkers."""

import ast
import functools
import inspect
import re
import sys
import typing
from collections.abc import Callable, Iterator
from contextlib import suppress
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

from pytest_doubles._sources import parse

CATCH_ALL = {inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD}

# Enough for the classes of a large project, without keeping all those that tests create on the fly.
CLASSES_KEPT = 10_000


def parameters_of(factory: Callable[..., Any]) -> dict[str, inspect.Parameter]:
    """The named parameters of a class or function, with their annotations resolved."""
    factory = typing.get_origin(factory) or factory
    constructor = _annotated_function_of(factory)
    # A function may hold the objects of a test: do not keep it.
    return (
        _parameters_of_class(factory, constructor) if isinstance(factory, type) else _parameters(factory, constructor)
    )


@functools.lru_cache(maxsize=CLASSES_KEPT)
def _parameters_of_class(cls: type, constructor: Callable[..., Any]) -> dict[str, inspect.Parameter]:
    """The constructor is part of the key: a test may replace it."""
    return _parameters(cls, constructor)


def _parameters(factory: Callable[..., Any], annotated: Callable[..., Any]) -> dict[str, inspect.Parameter]:
    parameters: dict[str, inspect.Parameter] = {}
    for function, taken in _calls_to_build(factory):
        hints = hints_of(annotated if function is factory else function, factory)
        for parameter in taken:
            if parameter.kind not in CATCH_ALL and parameter.name not in parameters:
                hint = hints.get(parameter.name, parameter.annotation)
                parameters[parameter.name] = parameter.replace(annotation=hint)
    return parameters


def _calls_to_build(factory: Callable[..., Any]) -> Iterator[tuple[Callable[..., Any], list[inspect.Parameter]]]:
    """The factory, then the constructors of its parents while `*args, **kwargs` pass everything to the next one."""
    parents = factory.__mro__[:-1] if isinstance(factory, type) else ()
    constructors = [vars(parent)["__init__"] for parent in parents if "__init__" in vars(parent)]
    for function in (factory, *constructors):
        try:
            taken = list(signature_of(function).parameters.values())
        except ValueError:  # Python does not know what some built-in types take, such as `Exception`.
            return
        yield function, taken if function is factory else taken[1:]
        if not {parameter.kind for parameter in taken} >= CATCH_ALL:
            return


def hints_of(function: Callable[..., Any], owner: Any = None) -> dict[str, Any]:
    """The types of the parameters, without those that cannot be read."""
    try:
        return typing.get_type_hints(function)
    except Exception:
        return _readable_hints_of(inspect.unwrap(function), owner)


def annotated_names_of(cls: type) -> set[str]:
    """The attributes a class only annotates, such as `dimension: int`."""
    return {name for base in cls.__mro__ for name in _raw_annotations(base)}


def written(annotation: Any) -> str:
    """An annotation as the user would write it."""
    return annotation.__name__ if isinstance(annotation, type | typing.TypeVar) else str(annotation)


def signature_of(factory: Callable[..., Any]) -> inspect.Signature:
    if sys.version_info >= (3, 14):
        import annotationlib

        return inspect.signature(factory, annotation_format=annotationlib.Format.STRING)
    return inspect.signature(factory)  # pragma: no cover (Python 3.13 and older)


def _annotated_function_of(factory: Callable[..., Any]) -> Callable[..., Any]:
    if not isinstance(factory, type):
        return factory
    constructor: Callable[..., Any] = factory.__init__  # type: ignore[misc]
    return constructor if constructor is not object.__init__ else factory.__new__


def _readable_hints_of(function: Callable[..., Any], owner: Any) -> dict[str, Any]:
    # The constructor of a named tuple says that it comes from a module that does not exist.
    homes = [definition.__module__ for definition in (function, owner) if definition]
    loaded = [sys.modules[home] for home in homes if home in sys.modules]
    names = _type_checking_names(loaded[0] if loaded else ModuleType(__name__))
    hints = {}
    for parameter, annotation in _raw_annotations(function).items():
        # One name that nothing defines says nothing about the other parameters.
        with suppress(Exception):
            hints[parameter] = names.evaluate(annotation)
    return hints


class _TypeCheckingNames(dict[str, Any]):
    """What the `if TYPE_CHECKING:` blocks of a module define. A line only runs when an annotation needs it."""

    def __init__(self, module: ModuleType):
        super().__init__()
        self._module = module
        self._lines = {name: line for line in _type_checking_lines(module) for name in _names_set_by(line)}

    def evaluate(self, annotation: Any) -> Any:
        used = self._lines.keys() | self.keys()
        names = {name: self[name] for name in re.findall(r"\w+", str(annotation)) if name in used}
        holder = SimpleNamespace(__annotations__={"annotation": annotation})
        return typing.get_type_hints(holder, vars(self._module), names)["annotation"]

    def __missing__(self, name: str) -> Any:
        line = self._lines.pop(name)
        # Once everything is loaded, these imports can run. The rest of this module has already run.
        exec(ast.unparse(line), vars(self._module), self)  # noqa: S102
        return self[name]


_type_checking_names = functools.cache(_TypeCheckingNames)


def _type_checking_lines(module: ModuleType) -> Iterator[ast.stmt]:
    file = getattr(module, "__file__", None)
    for node in parse(Path(file)).body if file else []:
        if isinstance(node, ast.If) and ast.unparse(node.test).split(".")[-1] == "TYPE_CHECKING":
            for line in node.body:
                yield from _one_import_per_line(line)


def _one_import_per_line(line: ast.stmt) -> list[ast.stmt]:
    match line:
        case ast.ImportFrom():
            return [ast.ImportFrom(line.module, [name], line.level) for name in line.names]
    return [line]


def _names_set_by(line: ast.stmt) -> Iterator[str]:
    for node in ast.walk(line):
        match node:
            case ast.alias():
                yield node.asname or node.name.split(".")[0]
            case ast.Name(ctx=ast.Store()):
                yield node.id


def _raw_annotations(annotated: Any) -> dict[str, Any]:
    if sys.version_info >= (3, 14):
        import annotationlib

        return annotationlib.get_annotations(annotated, format=annotationlib.Format.STRING)
    return inspect.get_annotations(annotated)  # pragma: no cover (Python 3.13 and older)
