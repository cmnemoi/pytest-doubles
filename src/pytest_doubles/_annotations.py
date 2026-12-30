"""Reads annotations, even those whose names are only imported for type checkers."""

import ast
import functools
import inspect
import sys
import typing
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any


def parameters_of(factory: Callable[..., Any]) -> dict[str, inspect.Parameter]:
    """The named parameters of a class or function, with their annotations resolved."""
    factory = typing.get_origin(factory) or factory
    hints = hints_of(_annotated_function_of(factory))
    return {
        name: parameter.replace(annotation=hints.get(name, parameter.annotation))
        for name, parameter in signature_of(factory).parameters.items()
        if parameter.kind not in (parameter.VAR_POSITIONAL, parameter.VAR_KEYWORD)
    }


def hints_of(function: Callable[..., Any]) -> dict[str, Any]:
    try:
        return typing.get_type_hints(function)
    except NameError:
        return _hints_with_type_checking_imports(function)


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
    constructor = factory.__init__ if factory.__init__ is not object.__init__ else factory.__new__  # type: ignore[misc]
    return typing.cast(Callable[..., Any], constructor)


def _hints_with_type_checking_imports(function: Callable[..., Any]) -> dict[str, Any]:
    function = inspect.unwrap(function)
    names = _type_checking_names(sys.modules[function.__module__])
    if sys.version_info < (3, 14):
        return typing.get_type_hints(function, localns=names)  # pragma: no cover (Python 3.13 and older)
    # Annotations are lazy since 3.14: evaluating them fails before any extra name can be given.
    scope = {**getattr(function, "__globals__", {}), **names}
    # The source comes from a module that Python has already run.
    return {name: eval(source, scope) for name, source in _raw_annotations(function).items()}  # noqa: S307


@functools.cache
def _type_checking_names(module: ModuleType) -> dict[str, Any]:
    """What the `if TYPE_CHECKING:` blocks of a module import. Once everything is loaded, they can run."""
    names: dict[str, Any] = {"__name__": module.__name__, "__package__": module.__package__}
    if file := getattr(module, "__file__", None):
        for node in ast.parse(Path(file).read_text(encoding="utf-8")).body:
            if isinstance(node, ast.If) and ast.unparse(node.test).split(".")[-1] == "TYPE_CHECKING":
                # The rest of this module has already run.
                exec(compile(ast.Module(node.body, []), file, "exec"), names)  # noqa: S102
    return names


def _raw_annotations(annotated: Any) -> dict[str, Any]:
    if sys.version_info >= (3, 14):
        import annotationlib

        return annotationlib.get_annotations(annotated, format=annotationlib.Format.STRING)
    return inspect.get_annotations(annotated)  # pragma: no cover (Python 3.13 and older)
