"""Dummies fill the parameters that a test never uses: they have the right type, and fail as soon as they are used."""

import inspect
import types
from collections.abc import Callable
from typing import Any, NoReturn

from pytest_doubles._annotations import annotated_names_of
from pytest_doubles._protocols import USED_BY_SYNTAX, set_by_constructor

Refuse = Callable[[str], NoReturn]

_USABLE = {
    "__init__": lambda self: None,
    # Those of a dataclass read its fields.
    "__repr__": object.__repr__,
    "__eq__": object.__eq__,
    "__hash__": object.__hash__,
}


def dummy_of(cls: type, refuse: Refuse) -> Any:
    try:
        return types.new_class(
            f"Dummy{cls.__name__}", (cls,), exec_body=lambda body: body.update(_members(cls, refuse))
        )()
    except Exception:  # The class cannot be inherited from: final, unusual metaclass...
        return _Opaque(refuse)


def _members(cls: type, refuse: Refuse) -> dict[str, Any]:
    attributes = annotated_names_of(cls) | {name for name in set_by_constructor(cls) if not name.startswith("_")}
    members: dict[str, Any] = {name: _refusing_property(name, refuse) for name in attributes}
    for name in dir(cls):
        if name.startswith("_") and name not in USED_BY_SYNTAX | getattr(cls, "__abstractmethods__", frozenset()):
            continue
        is_method = callable(getattr(cls, name, None))
        members[name] = _refusing_method(name, refuse) if is_method else _refusing_property(name, refuse)
    constants = {name for name, value in inspect.getmembers_static(cls) if _is_constant(value)}
    kept = {name: member for name, member in members.items() if name not in constants}
    return {**kept, **_USABLE, "__module__": __name__}


def _is_constant(value: Any) -> bool:
    """Such as `CURRENCY = "EUR"`, or a class written inside the port."""
    return isinstance(value, type) or not (callable(value) or hasattr(value, "__get__"))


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
