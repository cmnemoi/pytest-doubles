"""The pytest side: test and fixture arguments annotated with a class of the project are built by type."""

import inspect
import types
from collections.abc import Callable, Generator, Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from pytest_doubles._annotations import hints_of
from pytest_doubles._dependency import Dependency, resolved
from pytest_doubles._doubles import DoubleFolders
from pytest_doubles._errors import AmbiguousDouble, DoublesError
from pytest_doubles._mocks import A_MOCK, is_mock, mock_of
from pytest_doubles._wiring import Wire, Wiring

_FIXTURE = type(pytest.fixture(lambda: None))


@dataclass
class _TestWiring:
    wiring: Wiring
    asked: dict[str, Dependency] = field(default_factory=dict)
    mocks: set[str] = field(default_factory=set)
    being_provided: set[str] = field(default_factory=set)


@dataclass
class _FixtureArguments:
    """The types that fixtures ask for. The same argument name may have another type in another file."""

    by_name: dict[str, dict[Path, Dependency]] = field(default_factory=dict)

    def visible_from(self, test_file: Path, name: str) -> Dependency | None:
        visible = [
            wanted
            for file, wanted in self.by_name.get(name, {}).items()
            if file == test_file or test_file.is_relative_to(file.parent)
        ]
        return visible[-1] if visible else None


_TEST_WIRING = pytest.StashKey[_TestWiring]()
_ARGUMENTS = pytest.StashKey[_FixtureArguments]()
_REGISTERED = pytest.StashKey[set[str]]()
_SCANNED = pytest.StashKey[bool]()
_FOLDERS = pytest.StashKey[DoubleFolders]()


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addini("doubles_paths", "folders where doubles are written (default: testpaths, or tests)", type="paths")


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
        _read_fixtures(collector, dict(vars(collector.obj)), resolved(collector.path))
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
    return isinstance(plugin, types.ModuleType) and Path(str(plugin.__file__)).name == "conftest.py"


def _asked_by(function: Callable[..., Any]) -> dict[str, Dependency]:
    try:
        hints = hints_of(function)
    except NameError:
        return {}
    dependencies = {name: _type_asked_by(hint) for name, hint in hints.items() if name != "return"}
    return {name: wanted for name, wanted in dependencies.items() if wanted}


def _type_asked_by(hint: Any) -> Dependency | None:
    if is_mock(hint):
        return A_MOCK
    wanted = Dependency.of(hint)
    return wanted if wanted and wanted.is_first_party else None


def _provider_of(argument: str) -> Callable[[pytest.FixtureRequest], Any]:
    def provide(request: pytest.FixtureRequest) -> Any:
        test = _wiring_of(request)
        wanted = test.asked.get(argument) or _type_in_fixtures(request, argument)
        if wanted in (None, A_MOCK):
            raise DoublesError(_unknown_type_message(argument, is_mock=argument in test.mocks))
        if argument in test.mocks:
            return mock_of(wanted)
        test.being_provided.add(argument)
        try:
            return test.wiring.get(wanted)
        finally:
            test.being_provided.remove(argument)

    return provide


@pytest.fixture
def wire(request: pytest.FixtureRequest) -> Wire:
    """Build a class or call a function with its dependencies: `wire(create_app, debug=True)`."""
    test = _wiring_of(request)

    def build(factory: Callable[..., Any], /, **values: Any) -> Any:
        _find_types_of_mocks(test, [factory])
        return test.wiring.build(factory, **values)

    return build


def _wiring_of(request: pytest.FixtureRequest) -> _TestWiring:
    stash = request.node.stash
    if _TEST_WIRING not in stash:
        doubles = _folders_of(request.config).seen_from(request.module)
        test = _TestWiring(Wiring(doubles, lambda wanted: _given(request, test, wanted)))
        stash[_TEST_WIRING] = test
        _read_signatures(request, test)
    test_wiring: _TestWiring = stash[_TEST_WIRING]
    return test_wiring


def _read_signatures(request: pytest.FixtureRequest, test: _TestWiring) -> None:
    # Without the arguments that pytest leaves alone, such as those of `mock.patch`.
    asked = {name: wanted for name, wanted in _asked_by(request.node.function).items() if name in request.fixturenames}
    in_fixtures = {name: wanted for name in request.fixturenames if (wanted := _type_in_fixtures(request, name))}
    everything = {**in_fixtures, **asked}
    test.mocks = {name for name, wanted in everything.items() if wanted == A_MOCK}
    test.asked = {name: wanted for name, wanted in asked.items() if name not in test.mocks}
    test.asked |= {name: in_fixtures[name] for name in test.mocks if in_fixtures.get(name, A_MOCK) != A_MOCK}
    _find_types_of_mocks(test, [wanted for name, wanted in everything.items() if name not in test.mocks])


def _find_types_of_mocks(test: _TestWiring, factories: Iterable[Callable[..., Any] | Dependency]) -> None:
    """A mock takes the type of the parameter that has its name."""
    for name in test.mocks - test.asked.keys():
        types = test.wiring.types_named(name, factories)
        if len(types) > 1:
            names = " or ".join(sorted(map(str, types)))
            raise AmbiguousDouble(
                f"`{name}: Mock` could replace {names}. Call the class with `wire` and pass it your own mock."
            )
        test.asked.update((name, wanted) for wanted in types)


def _type_in_fixtures(request: pytest.FixtureRequest, argument: str) -> Dependency | None:
    return request.config.stash[_ARGUMENTS].visible_from(resolved(request.node.path), argument)


def _unknown_type_message(argument: str, is_mock: bool) -> str:
    if is_mock:
        return (
            f"Nothing that the test asks for has a parameter named `{argument}` with a class as its type, "
            "so this mock would replace nothing. Use the name of a constructor parameter."
        )
    return f"Nothing gives the type of `{argument}`. Annotate it in the test signature."


def _given(request: pytest.FixtureRequest, test: _TestWiring, wanted: Dependency) -> list[Any]:
    """What the test receives, the code under test receives too."""
    names = [name for name, asked in test.asked.items() if wanted.accepts(asked) and name not in test.being_provided]
    return [request.getfixturevalue(name) for name in names]


def _folders_of(config: pytest.Config) -> DoubleFolders:
    if _FOLDERS not in config.stash:
        config.stash[_FOLDERS] = DoubleFolders(_double_folders(config))
    return config.stash[_FOLDERS]


def _double_folders(config: pytest.Config) -> tuple[Path, ...]:
    chosen: list[Path] = config.getini("doubles_paths")
    folders = chosen or [config.rootpath / path for path in config.getini("testpaths")]
    # The root of the project also holds the real implementations: they are not doubles.
    folders = [folder.resolve() for folder in folders if folder.is_dir() and folder.resolve() != config.rootpath]
    return tuple(folders) or (config.rootpath / "tests",)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item: pytest.Item) -> Iterator[None]:
    """An `except Exception` in the code under test must not hide a missing double."""
    yield
    if _TEST_WIRING in item.stash and (refused := item.stash[_TEST_WIRING].wiring.refused_uses):
        pytest.fail("\n".join(dict.fromkeys(refused)), pytrace=False)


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
