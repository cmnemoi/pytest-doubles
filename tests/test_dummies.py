"""A dummy never runs the code of the class that it stands for."""

import copy
import functools
import gc
import time
from collections import UserDict
from collections.abc import Callable, Iterator
from datetime import tzinfo
from typing import Any, NamedTuple, NoReturn

import pytest

from pytest_doubles import MissingDouble
from pytest_doubles._dummies import dummy_of

ran: list[str] = []


@pytest.fixture(autouse=True)
def no_real_code() -> Iterator[None]:
    ran.clear()
    yield
    assert ran == []


def refuse(member: str) -> NoReturn:
    raise MissingDouble(member)


def real(name: str) -> Callable[..., Any]:
    return lambda *_, **__: ran.append(name)


BUILT_IN = (int, float, complex, str, bytes, list, dict, set, memoryview, UserDict)
OPERATORS = {name for cls in BUILT_IN for name in dir(cls) if name.startswith("__") and callable(getattr(cls, name))}
OTHERS = {"__bool__", "__bytes__", "__call__", "__enter__", "__exit__", "__aenter__", "__aexit__", "__await__"}
OTHERS |= {"__aiter__", "__anext__", "__next__", "__fspath__", "__matmul__", "__setattr__", "__delattr__", "__copy__"}
REFUSED = sorted(
    (OPERATORS | OTHERS) - set(dir(object)) - {"__class_getitem__"} | {"__setattr__", "__delattr__", "__lt__"}
)


@pytest.mark.parametrize("name", REFUSED)
def test_should_refuse_the_operators_of_a_class(name: str) -> None:
    dummy = dummy_of(type("Client", (), {name: real(name)}), refuse)

    with pytest.raises(MissingDouble, match=name):
        getattr(type(dummy), name)(dummy)


@pytest.mark.parametrize("use", [str, repr, format, hash, lambda dummy: dummy == 1, lambda dummy: dummy != 1])
def test_should_let_the_code_show_and_compare_a_dummy(use: Callable[[Any], object]) -> None:
    names = ("__str__", "__repr__", "__format__", "__hash__", "__eq__", "__ne__", "__getattribute__")
    dummy = dummy_of(type("Client", (), {name: real(name) for name in names}), refuse)

    use(dummy)


def test_should_refuse_what_a_dynamic_client_makes_up() -> None:
    dummy = dummy_of(type("Client", (), {"__getattr__": real("charge")}), refuse)

    with pytest.raises(MissingDouble, match="charge"):
        dummy.charge(90)


def test_should_not_make_up_the_special_methods_of_a_dynamic_client() -> None:
    dummy = dummy_of(type("Client", (), {"__getattr__": real("__html__")}), refuse)

    assert not hasattr(dummy, "__html__")


def test_should_refuse_what_a_proxy_forwards() -> None:
    dummy = dummy_of(type("Client", (), {"__getattribute__": real("charge")}), refuse)

    with pytest.raises(MissingDouble, match="charge"):
        dummy.charge(90)


def test_should_refuse_a_private_method() -> None:
    dummy = dummy_of(type("Client", (), {"_send": real("_send")}), refuse)

    with pytest.raises(MissingDouble, match="_send"):
        dummy._send()


@pytest.mark.parametrize(
    "wrap", [staticmethod, classmethod, functools.partialmethod, functools.singledispatchmethod, functools.partial]
)
def test_should_keep_a_method_until_the_code_calls_it(wrap: Callable[[Any], object]) -> None:
    send = dummy_of(type("Client", (), {"send": wrap(real("send"))}), refuse).send

    with pytest.raises(MissingDouble, match="send"):
        send()


def test_should_refuse_a_function_of_python() -> None:
    dummy = dummy_of(type("Client", (), {"now": time.time}), refuse)

    with pytest.raises(MissingDouble, match="now"):
        dummy.now()


def test_should_refuse_an_object_shared_by_the_class() -> None:
    session = type("Session", (), {"post": real("post")})()
    dummy = dummy_of(type("Client", (), {"session": session, "currency": "EUR"}), refuse)

    assert dummy.currency == "EUR"
    with pytest.raises(MissingDouble, match="session"):
        dummy.session.post()


def test_should_leave_the_classes_written_in_a_class() -> None:
    config = type("Config", (), {})
    dummy = dummy_of(type("Client", (), {"__config__": config, "Config": config}), refuse)

    assert dummy.__config__ is dummy.Config is config


def test_should_not_read_the_descriptors_of_the_class() -> None:
    dummy = dummy_of(type("Client", (), {"region": type("Region", (), {"__get__": real("__get__")})()}), refuse)

    with pytest.raises(MissingDouble, match="region"):
        dummy.region  # noqa: B018


def test_should_not_enter_the_registry_of_the_class() -> None:
    client = type("Client", (), {"__init_subclass__": classmethod(real("__init_subclass__"))})

    assert isinstance(dummy_of(client, refuse), client)


def test_should_not_build_the_only_instance_of_a_singleton() -> None:
    meta = type("Singleton", (type,), {"__call__": real("Singleton.__call__")})
    client: type = meta("Client", (), {"__new__": real("__new__")})

    assert isinstance(dummy_of(client, refuse), client)


def test_should_not_copy_a_dummy() -> None:
    dummy = dummy_of(type("Client", (), {"__new__": real("__new__")}), refuse)

    with pytest.raises(MissingDouble, match="__new__"):
        copy.copy(dummy)


def test_should_not_clean_up_what_was_never_opened() -> None:
    dummy_of(type("Client", (), {"__del__": real("__del__")}), refuse)

    gc.collect()


class Point(NamedTuple):
    x: int


@pytest.mark.parametrize(
    "cls", [Point, type("Settings", (dict,), {}), type("Failure", (ValueError,), {}), type("Zone", (tzinfo,), {})]
)
def test_should_keep_the_type_of_a_class_that_inherits_from_a_built_in(cls: type) -> None:
    assert isinstance(dummy_of(cls, refuse), cls)
