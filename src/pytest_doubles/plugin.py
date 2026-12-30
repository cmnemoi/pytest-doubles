"""The pytest side: test and fixture arguments annotated with a class of the project are built by type."""

import inspect
import types
from collections.abc import Callable, Generator, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from pytest_doubles._annotations import hints_of
from pytest_doubles._dependency import Dependency
from pytest_doubles._errors import DoublesError
from pytest_doubles._fakes import Fakes
from pytest_doubles._wiring import Wire, Wiring

_FIXTURE = type(pytest.fixture(lambda: None))


@dataclass
class _TestWiring:
    wiring: Wiring
    asked: dict[str, Dependency]
    being_provided: set[str] = field(default_factory=set)


@dataclass
class _FixtureArguments:
    """The types that fixtures ask for. The same argument name may have another type in another file."""

    by_name: dict[str, dict[Path, Dependency]] = field(default_factory=dict)

    def visible_from(self, test_file: Path, name: str) -> Dependency:
        visible = [
            wanted
            for file, wanted in self.by_name.get(name, {}).items()
            if file == test_file or test_file.is_relative_to(file.parent)
        ]
        if not visible:
            raise DoublesError(f"Nothing gives the type of `{name}`. Annotate it in the test signature.")
        return visible[-1]


_TEST_WIRING = pytest.StashKey[_TestWiring]()
_ARGUMENTS = pytest.StashKey[_FixtureArguments]()
_REGISTERED = pytest.StashKey[set[str]]()
_SCANNED = pytest.StashKey[bool]()


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addini("doubles_fakes", "folders where fakes are written (default: testpaths, or tests)", type="paths")


def pytest_configure(config: pytest.Config) -> None:
    config.stash[_ARGUMENTS] = _FixtureArguments()
    config.stash[_REGISTERED] = set()


def pytest_plugin_registered(plugin: object, manager: pytest.PytestPluginManager) -> None:
    if isinstance(plugin, types.ModuleType) and _is_conftest(plugin):
        _conftests_waiting.append(plugin)


_conftests_waiting: list[types.ModuleType] = []


@pytest.hookimpl(tryfirst=True)
def pytest_pycollect_makeitem(collector: pytest.Module | pytest.Class, name: str, obj: object) -> None:
    while _conftests_waiting:
        conftest = _conftests_waiting.pop()
        _read_fixtures(collector, vars(conftest), Path(conftest.__file__ or "").resolve())
    if _SCANNED not in collector.stash:
        collector.stash[_SCANNED] = True
        _read_fixtures(collector, dict(vars(collector.obj)), collector.path.resolve())
    if inspect.isfunction(obj) and collector.funcnamefilter(name):
        for argument in _asked_by(obj):
            _register(collector, argument)


def _read_fixtures(collector: pytest.Collector, namespace: dict[str, Any], file: Path) -> None:
    arguments = collector.config.stash[_ARGUMENTS].by_name
    for fixture in [value for value in namespace.values() if isinstance(value, _FIXTURE)]:
        for argument, wanted in _asked_by(inspect.unwrap(fixture)).items():
            arguments.setdefault(argument, {})[file] = wanted
            _register(collector, argument)


def _register(collector: pytest.Collector, argument: str) -> None:
    registered = collector.config.stash[_REGISTERED]
    if not registered:
        # Fixtures of plugins are the only ones that ours would hide.
        registered.update(_fixtures_of_plugins(collector.config.pluginmanager))
    if argument not in registered:
        registered.add(argument)
        # On the session, the widest node: any fixture of the project with the same name takes over.
        pytest.register_fixture(name=argument, func=_provider_of(argument), node=collector.session)


def _fixtures_of_plugins(manager: pytest.PytestPluginManager) -> set[str]:
    plugins = [plugin for plugin in manager.get_plugins() if not _is_conftest(plugin)]
    values = [inspect.getattr_static(plugin, name, None) for plugin in plugins for name in dir(plugin)]
    return {value.name for value in values if isinstance(value, _FIXTURE)}


def _is_conftest(plugin: object) -> bool:
    return isinstance(plugin, types.ModuleType) and Path(plugin.__file__ or "").name == "conftest.py"


def _asked_by(function: Callable[..., Any]) -> dict[str, Dependency]:
    try:
        hints = hints_of(function)
    except NameError:
        return {}
    dependencies = {name: Dependency.of(hint) for name, hint in hints.items() if name != "return"}
    return {name: wanted for name, wanted in dependencies.items() if wanted and wanted.is_first_party}


def _provider_of(argument: str) -> Callable[[pytest.FixtureRequest], Any]:
    def provide(request: pytest.FixtureRequest) -> Any:
        test = _wiring_of(request)
        arguments = request.config.stash[_ARGUMENTS]
        wanted = test.asked.get(argument) or arguments.visible_from(request.node.path.resolve(), argument)
        test.being_provided.add(argument)
        try:
            return test.wiring.get(wanted)
        finally:
            test.being_provided.remove(argument)

    return provide


@pytest.fixture
def wire(request: pytest.FixtureRequest) -> Wire:
    """Build a class or call a function with its dependencies: `wire(create_app, debug=True)`."""
    return _wiring_of(request).wiring.build


def _wiring_of(request: pytest.FixtureRequest) -> _TestWiring:
    stash = request.node.stash
    if _TEST_WIRING not in stash:
        fakes = Fakes(_fake_folders(request.config), request.node.path.resolve())
        test = _TestWiring(
            Wiring(fakes, lambda wanted: _given(request, test, wanted)), _asked_by(request.node.function)
        )
        stash[_TEST_WIRING] = test
    test_wiring: _TestWiring = stash[_TEST_WIRING]
    return test_wiring


def _given(request: pytest.FixtureRequest, test: _TestWiring, wanted: Dependency) -> list[Any]:
    """What the test receives, the code under test receives too."""
    names = [name for name, asked in test.asked.items() if wanted.accepts(asked) and name not in test.being_provided]
    return [request.getfixturevalue(name) for name in names]


def _fake_folders(config: pytest.Config) -> tuple[Path, ...]:
    chosen: list[Path] = config.getini("doubles_fakes")
    folders = chosen or [config.rootpath / path for path in config.getini("testpaths")]
    # The root of the project also holds the real implementations: they are not fakes.
    folders = [folder.resolve() for folder in folders if folder.is_dir() and folder.resolve() != config.rootpath]
    return tuple(folders) or (config.rootpath / "tests",)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item: pytest.Item) -> Iterator[None]:
    """An `except Exception` in the code under test must not hide a missing fake."""
    yield
    if _TEST_WIRING in item.stash and (missing := item.stash[_TEST_WIRING].wiring.missing_fakes):
        pytest.fail("\n".join(dict.fromkeys(missing)), pytrace=False)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item: pytest.Item) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    report = yield
    if report.failed and _TEST_WIRING in item.stash:
        report.sections.append(("pytest-doubles wiring", _describe(item.stash[_TEST_WIRING].wiring)))
    return report


def _describe(wiring: Wiring) -> str:
    instances = [f"{wanted}: {type(instance).__name__}" for wanted, instance in wiring.instances.items()]
    return "\n".join(
        [*instances, *(f"{default} (real default, kept)" for default in dict.fromkeys(wiring.kept_defaults))]
    )
