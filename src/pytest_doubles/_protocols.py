"""Tells whether a class satisfies a `Protocol` without inheriting from it, as a type checker does."""

import inspect
import types
import typing
from collections.abc import Callable
from typing import Any

from pytest_doubles._annotations import annotated_names_of, hints_of, signature_of

USED_BY_SYNTAX = frozenset(
    f"__{name}__"
    for name in (
        *("call", "enter", "exit", "aenter", "aexit", "iter", "next", "aiter", "anext"),
        *("await", "getitem", "setitem", "delitem", "contains", "len"),
    )
)

_CATCH_ALL = {inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD}
_UNIONS = (typing.Union, types.UnionType)

Specialize = Callable[[Any], Any]


def is_protocol(cls: type) -> bool:
    return bool(getattr(cls, "_is_protocol", False))


def is_port(cls: type) -> bool:
    return inspect.isabstract(cls) or is_protocol(cls)


def members_of(protocol: type) -> set[str]:
    owners = [base for base in protocol.__mro__ if is_protocol(base) and base is not typing.Protocol]
    names = {name for owner in owners for name in (*vars(owner), *annotated_names_of(owner))}
    return {name for name in names if not name.startswith("_") or name in USED_BY_SYNTAX}


def satisfies(candidate: type, protocol: type, specialize: Specialize) -> bool:
    """Whether the candidate has every member of the protocol, with compatible signatures.

    The heir of another port is left out: two ports may look the same and mean different things.
    """
    members = members_of(protocol)
    if not members or any(is_port(base) for base in candidate.__mro__):
        return False
    return all(_has_member(candidate, protocol, name, specialize) for name in members)


def _has_member(candidate: type, protocol: type, name: str, specialize: Specialize) -> bool:
    expected, offered = (inspect.getattr_static(cls, name, None) for cls in (protocol, candidate))
    if not inspect.isfunction(expected):
        return offered is not None or name in annotated_names_of(candidate) or name in set_by_constructor(candidate)
    if not inspect.isfunction(offered):
        return callable(getattr(candidate, name, None)) and offered is not None
    is_same_kind = inspect.iscoroutinefunction(expected) == inspect.iscoroutinefunction(offered)
    return is_same_kind and _accepts_same_calls(offered, expected) and _has_fitting_types(offered, expected, specialize)


def set_by_constructor(cls: type) -> tuple[str, ...]:
    code = getattr(inspect.getattr_static(cls, "__init__", None), "__code__", None)
    return code.co_names if code else ()


def _accepts_same_calls(offered: Callable[..., Any], expected: Callable[..., Any]) -> bool:
    accepted, passed = _parameters(offered), _parameters(expected)
    if {parameter.kind for parameter in accepted.values()} >= _CATCH_ALL:
        return True
    extra = [parameter for name, parameter in accepted.items() if name not in passed]
    return passed.keys() <= accepted.keys() and all(map(_is_optional, extra))


def _is_optional(parameter: inspect.Parameter) -> bool:
    return parameter.default is not parameter.empty or parameter.kind in _CATCH_ALL


def _parameters(function: Callable[..., Any]) -> dict[str, inspect.Parameter]:
    """The parameters after `self`."""
    return dict(list(signature_of(function).parameters.items())[1:])


def _has_fitting_types(offered: Callable[..., Any], expected: Callable[..., Any], specialize: Specialize) -> bool:
    try:
        given, wanted = hints_of(offered), hints_of(expected)
    except NameError:
        return True
    pairs = {name: (specialize(hint), given.get(name, Any)) for name, hint in wanted.items()}
    expected_return, double_return = pairs.pop("return", (Any, Any))
    # A double may accept more than its port, and return something more precise.
    return _fits(double_return, expected_return) and all(
        _fits(hint, double_hint) for hint, double_hint in pairs.values()
    )


def _fits(narrow: Any, wide: Any) -> bool:
    """Whether a type fits in another one. In doubt, yes: this only rules out clear mismatches."""
    if narrow == wide or _fits_anything(narrow) or _fits_anything(wide):
        return True
    if typing.get_origin(narrow) in _UNIONS:
        return all(_fits(option, wide) for option in typing.get_args(narrow))
    if typing.get_origin(wide) in _UNIONS:
        return any(_fits(narrow, option) for option in typing.get_args(wide))
    narrow_class, wide_class = typing.get_origin(narrow) or narrow, typing.get_origin(wide) or wide
    try:
        if not issubclass(narrow_class, wide_class):
            return False
    except TypeError:
        return True
    return all(map(_fits, typing.get_args(narrow), typing.get_args(wide)))


def _fits_anything(hint: Any) -> bool:
    return hint is Any or isinstance(hint, typing.TypeVar)
