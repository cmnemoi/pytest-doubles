"""The report on open source projects tells the errors of the plugin from those of the projects."""

import json
from pathlib import Path

import pytest

from tools.build_every_class import _outcome_of
from tools.try_projects import Comparison, read_statuses

PACKAGE = """
from abc import ABC, abstractmethod
class Clock(ABC):
    @abstractmethod
    def now(self): ...
class Shop:
    def __init__(self, clock: Clock): ...
class Needy:
    def __init__(self, size: int): ...
class Broken:
    def __init__(self): raise OSError
class Impatient:
    def __init__(self, clock: Clock): clock.now()
"""


def test_should_ask_for_each_class_of_a_package(pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch) -> None:
    pytester.makepyfile(
        **{"bakery/__init__": PACKAGE, "bakery/broken": "raise OSError", "bakery/more": "class More: ..."}
    )
    pytester.makepyfile("from tools import build_every_class\nbuild_every_class.write_tests(globals())")
    monkeypatch.syspath_prepend(pytester.path)
    monkeypatch.setenv("PROJECT_PACKAGE", "bakery")
    monkeypatch.setenv("PROJECT_REPORT", "report.json")

    pytester.runpytest_inprocess("-p", "tools.build_every_class", "-p", "no:asyncio")

    report = json.loads(pytester.path.joinpath("report.json").read_text())
    assert report == {"outcomes": {"built": 3, "refused": 2, "failed": 1}, "crashes": []}


@pytest.mark.parametrize(("function", "outcome"), [("_find", "crashed"), ("_build", "failed")])
def test_should_notice_an_error_of_the_plugin(function: str, outcome: str) -> None:
    scope: dict[str, object] = {}
    exec(compile(f"def {function}(): raise KeyError", "/pytest_doubles/_wiring.py", "exec"), scope)

    with pytest.raises(KeyError) as error:
        scope[function]()  # type: ignore[operator]

    assert _outcome_of(error) == outcome


def test_should_not_trust_a_project_whose_tests_all_fail() -> None:
    broken = {"shop::open": "error"}

    assert Comparison(broken, broken, 1, 1).problems == ["No test passes, even without the plugin."]


def test_should_show_the_tests_that_the_plugin_changes(tmp_path: Path) -> None:
    report = tmp_path / "tests.xml"
    report.write_text(
        '<testsuite><testcase classname="shop" name="open"/>'
        '<testcase classname="shop" name="close"><properties/><failure/></testcase></testsuite>'
    )

    comparison = Comparison(
        {"shop::open": "passed", "shop::close": "passed", "shop::sell": "passed"}, read_statuses(report), 1, 1
    )

    assert comparison.problems == ["shop::close: passed -> failure", "shop::sell: passed -> absent"]
