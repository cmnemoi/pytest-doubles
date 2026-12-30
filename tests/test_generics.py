"""Generic classes: the type arguments tell which double fits."""

import pytest

from tests.conftest import Run

APP = """
from abc import ABC, abstractmethod
from typing import Generic, TypeVar
Item = TypeVar("Item")
Key = TypeVar("Key")
class Port(ABC, Generic[Item]):
    @abstractmethod
    def call(self) -> Item: ...
class Service:
    def __init__(self, port: Port[int]): self.port = port
class Archive(Generic[Item]):
    def __init__(self, port: Port[Item]): self.port = port
class Index(ABC, Generic[Key, Item]):
    @abstractmethod
    def find(self, key: Key) -> Item: ...
"""

NUMBERS = "class Numbers(Port[int]):\n    def call(self): return 1\n"


def test_should_find_a_generic_double_written_in_another_file(run: Run) -> None:
    run("def test_it(service: Service): assert service.port.call() == 1", app=APP, doubles=NUMBERS).assert_outcomes(
        passed=1
    )


def test_should_remember_the_type_given_by_a_distant_parent(run: Run) -> None:
    doubles = "class Base(Port[int]): ...\nclass Middle(Base): ...\nclass Last(Middle):\n    def call(self): return 1"
    run("def test_it(service: Service): assert service.port.call() == 1", app=APP, doubles=doubles).assert_outcomes(
        passed=1
    )


def test_should_accept_a_double_that_does_not_give_a_type(run: Run) -> None:
    doubles = "class Loose(Port):\n    def call(self): return 1"
    run("def test_it(service: Service): assert service.port.call() == 1", app=APP, doubles=doubles).assert_outcomes(
        passed=1
    )


def test_should_accept_any_double_when_the_code_does_not_give_a_type(run: Run) -> None:
    app = f"{APP}\nclass Vague(Generic[Item]):\n    def __init__(self, port: Port): self.port = port"
    test = "def test_it(vague: Vague[str]): assert vague.port.call() == 1"
    run(test, app=app, doubles=NUMBERS).assert_outcomes(passed=1)


def test_should_give_the_prepared_double_of_the_same_type(run: Run) -> None:
    test = """
class Memory(Port[Item]):
    def __init__(self, item: Item = 0): self.item = item
    def call(self): return self.item
@pytest.fixture
def prepared() -> Memory[int]: return Memory(7)
def test_it(service: Service, prepared: Memory[int]): assert service.port is prepared
"""
    run(test, app=APP).assert_outcomes(passed=1)


def test_should_build_a_generic_class_that_contains_itself(run: Run) -> None:
    app = f"{APP}\nclass Box(Generic[Item]):\n    def __init__(self, content: Item): self.content = content"
    app += "\nclass Toy: ..."
    test = "def test_it(box: Box[Box[Toy]]): assert isinstance(box.content.content, Toy)"
    run(test, app=app).assert_outcomes(passed=1)


@pytest.mark.parametrize(
    ("asked", "shown"),
    [("Index[int, str]", "Index[[]int, str]"), ("Archive", "Port[[]Item]"), ("Archive[str]", "Port[[]str]")],
)
def test_should_show_the_types_of_a_missing_double(run: Run, asked: str, shown: str) -> None:
    use = "asked.find(1)" if "Index" in asked else "asked.port.call()"
    result = run(f"def test_it(asked: {asked}): {use}", app=APP)

    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines([f"*was used, but {shown} has no test double*"])
