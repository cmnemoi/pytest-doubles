"""Finding the doubles takes time: the plugin does it once, whatever the number of tests."""

import ast
import gc
import sys
import weakref
from collections.abc import Callable
from pathlib import Path
from types import FrameType

import pytest

from pytest_doubles import Wire, _sources
from pytest_doubles._annotations import parameters_of
from pytest_doubles._dependency import Dependency
from tests.conftest import Run


class Connection: ...


PORTS = {
    "abstract class": (
        "class Clock(ABC):\n    @abstractmethod\n    def now(self) -> int: ...",
        "class FakeClock(Clock):",
    ),
    "protocol": ("class Clock(Protocol):\n    def now(self) -> int: ...", "class FakeClock:"),
}


@pytest.mark.parametrize("kind", PORTS)
def test_should_not_search_again_at_each_test(run: Run, kind: str) -> None:
    port, fake = PORTS[kind]
    app = f"from abc import ABC, abstractmethod\nfrom typing import Protocol\n{port}\n"
    app += "class Service:\n    def __init__(self, clock: Clock): self.clock = clock"

    def run_tests(number: int) -> None:
        tests = "\n".join(f"def test_{i}(service: Service): assert service.clock.now() == 1" for i in range(number))
        result = run(tests, app=app, fakes=f"{fake}\n    def now(self) -> int: return 1")
        result.assert_outcomes(passed=number)

    run_tests(1)
    more_calls = calls_made_by(lambda: run_tests(30)) - calls_made_by(lambda: run_tests(10))

    assert more_calls / 20 < 5_000


def test_should_look_once_at_the_classes_that_a_test_file_imports(run: Run) -> None:
    """A test file may import many classes of the project, and need many ports."""

    def calls_for_each_import(ports: int) -> float:
        def run_test(imported: int) -> None:
            app = "from typing import Protocol\n"
            app += "".join(f"class Port{i}(Protocol):\n    def call_{i}(self): ...\n" for i in range(ports))
            app += "".join(f"class Imported{i}: ...\n" for i in range(imported))
            asked = ", ".join(f"port_{i}: Port{i}" for i in range(ports))
            run(f"def test_it({asked}): ...", app=app).assert_outcomes(passed=1)

        run_test(0)
        return (calls_made_by(lambda: run_test(100)) - calls_made_by(lambda: run_test(0))) / 100

    assert calls_for_each_import(ports=10) - calls_for_each_import(ports=1) < 5


def test_should_not_parse_the_files_that_have_nothing_to_do_with_the_test(
    run: Run, pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    others = pytester.mkpydir("checks/others")
    others.joinpath("test_other.py").write_text('"""Tests."""\ndef test_other(): ...')
    others.joinpath("helpers.py").write_text("class Helper:\n    def help(self): ...")
    parsed = []
    parse = _sources.parse

    def spy(file: Path) -> ast.Module:
        parsed.append(file.name)
        return parse(file)

    monkeypatch.setattr(_sources, "parse", spy)
    app, fakes = PORTS["protocol"]

    result = run("def test_it(clock: Clock): ...", app=f"from typing import Protocol\n{app}", fakes=f"{fakes} ...")

    result.assert_outcomes(passed=2)
    assert set(parsed) == {"fakes.py"}


def test_should_read_a_constructor_once() -> None:
    assert parameters_of(Dependency) is parameters_of(Dependency)


def test_should_not_keep_what_a_function_holds(wire: Wire) -> None:
    connection = Connection()
    kept = weakref.ref(connection)
    wire(lambda opened=connection: opened)

    del connection
    gc.collect()

    assert kept() is None


def calls_made_by(action: Callable[[], None]) -> int:
    """Unlike a duration, this number does not depend on the machine."""
    calls = 0

    def count(_: FrameType, event: str, __: object) -> None:
        nonlocal calls
        calls += event == "call"

    before = sys.getprofile()
    sys.setprofile(count)
    try:
        action()
    finally:
        sys.setprofile(before)
    return calls


def test_should_follow_a_constructor_replaced_by_one_test(run: Run) -> None:
    test = """
def test_before(service: Service): assert service.port.size == 1

def test_replaced(monkeypatch, wire):
    def constructor(self, other: Port, name="new"): self.name, self.other = name, other
    monkeypatch.setattr(Service, "__init__", constructor)
    assert wire(Service).name == "new"

def test_after(service: Service): assert service.port.size == 1
"""
    fakes = "class FakePort(Port):\n    size = 1\n    def call(self): ...\n    def __enter__(self): ..."
    run(test, fakes=fakes).assert_outcomes(passed=3)


def test_should_find_lookalikes_in_each_test_file_outside_the_folders(pytester: pytest.Pytester) -> None:
    app = "from typing import Protocol\nclass Clock(Protocol):\n    def now(self) -> int: ..."
    test = "from app import *\nclass FakeClock:\n    def now(self) -> int: return {0}\n"
    test += "def test_{0}(clock: Clock): assert clock.now() == {0}"
    pytester.makepyfile(app=app, test_one=test.format(1), test_two=test.format(2))

    pytester.runpytest_inprocess("-p", "no:asyncio", "-o", "pythonpath=.").assert_outcomes(passed=2)


def test_should_not_keep_the_syntax_trees_of_the_files(run: Run) -> None:
    """Python looks at each living object again and again: thousands of trees slow down the whole test suite."""
    app = "from __future__ import annotations\nimport typing\nif typing.TYPE_CHECKING: from nowhere import Missing\n"
    app += "class Clock: ...\nclass Shop:\n    def __init__(self, clock: Clock, missing: Missing = None): ..."

    run("def test_it(shop: Shop): ...", app=app, fakes="class FakeClock(Clock): ...").assert_outcomes(passed=1)

    assert not [kept for kept in gc.get_objects() if isinstance(kept, ast.Module)]
