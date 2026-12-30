"""Stand-ins for missing fakes: they have the right type, and fail as soon as they are used."""

import inspect
import types
from collections.abc import Callable
from typing import Any, NoReturn

from pytest_doubles._annotations import annotated_names_of
from pytest_doubles._protocols import USED_BY_SYNTAX

Refuse = Callable[[str], NoReturn]


def refusal_of(cls: type, refuse: Refuse) -> Any:
    try:
        return types.new_class(f"No{cls.__name__}", (cls,), exec_body=lambda body: body.update(_members(cls, refuse)))()
    except Exception:  # The class cannot be inherited from: final, unusual metaclass...
        return _Opaque(refuse)


def _members(cls: type, refuse: Refuse) -> dict[str, Any]:
    members: dict[str, Any] = {name: _refusing_property(name, refuse) for name in annotated_names_of(cls)}
    for name in dir(cls):
        if name.startswith("_") and name not in USED_BY_SYNTAX | getattr(cls, "__abstractmethods__", frozenset()):
            continue
        is_method = callable(getattr(cls, name, None))
        members[name] = _refusing_method(name, refuse) if is_method else _refusing_property(name, refuse)
    constants = {
        name for name, value in inspect.getmembers_static(cls) if not callable(value) and not hasattr(value, "__get__")
    }
    kept = {name: member for name, member in members.items() if name not in constants}
    return {**kept, "__init__": lambda self: None, "__module__": __name__}


def _refusing_method(name: str, refuse: Refuse) -> Callable[..., NoReturn]:
    return lambda *_, **__: refuse(name)


def _refusing_property(name: str, refuse: Refuse) -> property:
    def read(_: object) -> NoReturn:
        refuse(name)

    return property(read)


class _Opaque:
    def __init__(self, refuse: Refuse):
        self.__refuse = refuse

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        self.__refuse(name)

    def __call__(self, *_: object, **__: object) -> NoReturn:
        self.__refuse("__call__")
