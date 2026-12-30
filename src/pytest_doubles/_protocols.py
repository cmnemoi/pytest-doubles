"""Tells whether a class satisfies a `Protocol` without inheriting from it, as a type checker does."""

import functools
import inspect
import types
import typing
from collections.abc import Callable
from typing import Any

from pytest_doubles._annotations import CLASSES_KEPT, annotated_names_of, hints_of, signature_of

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


@functools.lru_cache(maxsize=CLASSES_KEPT)
def members_of(protocol: type) -> frozenset[str]:
    names = annotated_names_of(protocol).union(*map(vars, protocol.__mro__))
    return frozenset(name for name in names if not name.startswith("_") or name in USED_BY_SYNTAX)


@functools.lru_cache(maxsize=CLASSES_KEPT)
def names_of(cls: type) -> frozenset[str]:
    """What an instance of this class may have: methods, attributes, and what the constructor sets."""
    return frozenset().union(dir(cls), annotated_names_of(cls), set_by_constructor(cls))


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
    code = getattr(cls.__init__, "__code__", None)  # type: ignore[misc]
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
    pairs = {name: (specialize(wanted[name]), given[name]) for name in wanted.keys() & given.keys()}
    # A double may accept more than its port, and return something more precise.
    return all(
        _fits(offered_hint, hint) if name == "return" else _fits(hint, offered_hint)
        for name, (hint, offered_hint) in pairs.items()
    )


def _fits(narrow: Any, wide: Any) -> bool:
    """Whether a type fits in another one. In doubt, yes: this only rules out clear mismatches."""
    if narrow == wide or Any in (narrow, wide):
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
