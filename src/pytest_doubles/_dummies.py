"""Dummies fill the parameters that a test never uses: they have the right type, and fail as soon as they are used."""

import functools
import inspect
import types
from collections.abc import Callable
from typing import Any, NoReturn

from pytest_doubles._annotations import annotated_names_of
from pytest_doubles._dependency import is_plain_value
from pytest_doubles._protocols import set_by_constructor

Refuse = Callable[[str], NoReturn]

_HARMLESS = {
    "__init__": lambda self: None,
    "__del__": lambda self: None,
    # Those of a class may read its fields, or call a service.
    **{name: getattr(object, name) for name in ("__repr__", "__str__", "__format__", "__eq__", "__ne__", "__hash__")},
    "__getattribute__": object.__getattribute__,
}
# Python reads the annotations of a class with them.
_ANNOTATIONS = frozenset({"__annotate__", "__annotate_func__"})
_METHODS = (classmethod, functools.partialmethod, functools.singledispatchmethod)


class _Unregistered:
    """Comes before the class in the heirs of the dummy: some classes keep a list of their heirs."""

    __slots__ = ()

    def __init_subclass__(cls, **_: object) -> None: ...


def dummy_of(cls: type, refuse: Refuse) -> Any:
    try:
        dummy_class = types.new_class(
            f"Dummy{cls.__name__}", (_Unregistered, cls), exec_body=lambda body: body.update(_members(cls, refuse))
        )
        # Calling the class would run the code of a singleton.
        return _creator_of(dummy_class.__base__)(dummy_class)
    except Exception:  # The class cannot be inherited from: final, unusual metaclass...
        return _Opaque(refuse)


def _creator_of(parent: Any) -> Callable[[type], Any]:
    """`object.__new__`, or the one of a built-in parent such as `dict`."""
    creators = (vars(base).get("__new__") for base in parent.__mro__)
    return next(creator for creator in creators if isinstance(creator, types.BuiltinFunctionType))


def _members(cls: type, refuse: Refuse) -> dict[str, Any]:
    inherited = dict(inspect.getmembers_static(cls))
    set_later = annotated_names_of(cls) | {name for name in set_by_constructor(cls) if not name.startswith("_")}
    members: dict[str, Any] = {name: _refusing_property(name, refuse) for name in set_later - inherited.keys()}
    for name, value in inherited.items():
        if _runs_code(name, value):
            members[name] = (_refusing_method if _is_method(value) else _refusing_property)(name, refuse)
    if "__getattr__" in inherited or inherited["__getattribute__"] is not object.__getattribute__:
        members["__getattr__"] = lambda _, name: _refuse_made_up(name, refuse)
    return {**members, **_HARMLESS, "__module__": __name__}


def _runs_code(name: str, value: Any) -> bool:
    if isinstance(value, type):  # Such as an enum written inside a port.
        return False
    if name.startswith("__"):
        return callable(value) and name not in _ANNOTATIONS and value is not vars(object).get(name)
    return not _is_constant(value)


def _is_constant(value: Any) -> bool:
    """Such as `CURRENCY = "EUR"`, but not a session that all the instances share."""
    return is_plain_value(type(value)) and not (callable(value) or hasattr(type(value), "__get__"))


def _is_method(value: Any) -> bool:
    return callable(value) or isinstance(value, _METHODS)


def _refusing_method(name: str, refuse: Refuse) -> Callable[..., NoReturn]:
    return lambda *_, **__: refuse(name)


def _refusing_property(name: str, refuse: Refuse) -> property:
    def read(_: object) -> NoReturn:
        refuse(name)

    return property(read)


def _refuse_made_up(name: str, refuse: Refuse) -> NoReturn:
    """Many clients of web services make up their methods when the code asks for them."""
    if name.startswith("__"):
        raise AttributeError(name)
    refuse(name)


class _Opaque:
    def __init__(self, refuse: Refuse):
        self.__refuse = refuse

    def __getattr__(self, name: str) -> Any:
        _refuse_made_up(name, self.__refuse)

    def __call__(self, *_: object, **__: object) -> NoReturn:
        self.__refuse("__call__")
