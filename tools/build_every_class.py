"""A pytest plugin that writes one test per class of a package. The test asks pytest-doubles for this class.

It runs in the environment of another project: it only needs pytest.
"""

import importlib
import json
import os
import pkgutil
import signal
import types
from collections import Counter
from collections.abc import Callable, Generator, Iterator
from contextlib import suppress
from pathlib import Path
from typing import Any

import pytest

SECONDS_PER_CLASS = 5
OUTCOMES = pytest.StashKey[Counter[str]]()
CRASHES = pytest.StashKey[list[str]]()


def write_tests(namespace: dict[str, Any]) -> None:
    """Called by the test file, which has nothing else to do."""
    exec(os.environ.get("PROJECT_SETUP", ""), {})
    for position, cls in enumerate(_classes_of(os.environ["PROJECT_PACKAGE"])):
        test = _test_that_asks_for(cls)
        test.__module__ = namespace["__name__"]
        namespace[f"test_{position}_{cls.__module__}.{cls.__qualname__}"] = test


def _test_that_asks_for(cls: type) -> Callable[[Any], None]:
    def test(built: Any) -> None: ...

    test.__annotations__ = {"built": cls}
    return test


def _classes_of(package: str) -> Iterator[type]:
    for module in _modules_of(package):
        # `isinstance` would wake up the lazy objects of Django.
        classes = [value for value in vars(module).values() if issubclass(type(value), type)]
        yield from dict.fromkeys(cls for cls in classes if cls.__module__ == module.__name__)


def _modules_of(package: str) -> Iterator[types.ModuleType]:
    root = importlib.import_module(package)
    yield root
    for module in pkgutil.walk_packages(root.__path__, f"{package}.", onerror=lambda name: None):
        if not module.name.endswith("__main__"):
            # Some modules need a database, another system, or a library that is not installed.
            with suppress(BaseException):
                yield importlib.import_module(module.name)


def pytest_configure(config: pytest.Config) -> None:
    config.stash[OUTCOMES] = Counter()
    config.stash[CRASHES] = []


@pytest.hookimpl(wrapper=True)
def pytest_runtest_protocol() -> Generator[None, object, object]:
    """Some constructors wait for a server or for a user."""

    def give_up(*_: object) -> None:
        raise TimeoutError(f"More than {SECONDS_PER_CLASS} seconds")

    signal.signal(signal.SIGALRM, give_up)
    signal.alarm(SECONDS_PER_CLASS)
    try:
        return (yield)
    finally:
        signal.alarm(0)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[None]
) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    report = yield
    if call.excinfo:
        outcome = _outcome_of(call.excinfo)
        item.config.stash[OUTCOMES][outcome] += 1
        if outcome == "crashed":
            item.config.stash[CRASHES].append(f"{item.name}: {call.excinfo.exconly()}")
    elif report.when == "call":
        item.config.stash[OUTCOMES]["built"] += 1
    return report


def _outcome_of(error: pytest.ExceptionInfo[BaseException]) -> str:
    """Whose fault it is. The error of pytest-doubles that says what to do is a good answer."""
    if " was used, but " in str(error.value) or type(error.value).__module__.startswith("pytest_doubles"):
        return "refused"
    last = error.traceback[-1]
    # `_build` calls the constructors: an error raised there comes from one written in C.
    is_ours = "pytest_doubles" in Path(last.path).parts and last.name != "_build"
    return "crashed" if is_ours else "failed"


def pytest_sessionfinish(session: pytest.Session) -> None:
    found = {"outcomes": session.config.stash[OUTCOMES], "crashes": session.config.stash[CRASHES]}
    Path(os.environ["PROJECT_REPORT"]).write_text(json.dumps(found), encoding="utf-8")
