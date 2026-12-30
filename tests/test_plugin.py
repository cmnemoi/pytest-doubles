"""What users see: messages, reports, and how pytest-doubles lives with other fixtures."""

import sys
from itertools import permutations

import pytest

from tests.conftest import APP, Run

FAKE = """
class {name}({parent}):
    size = 1
    def call(self): return "{name}"
    def __enter__(self): ...
"""


def fake(name: str, parent: str = "Port") -> str:
    return FAKE.format(name=name, parent=parent)


def test_should_fail_even_if_the_code_hides_the_missing_fake(run: Run) -> None:
    result = run("def test_it(service: Service): assert service.run() == 'hidden'")

    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(
        [
            "Port.call was used, but Port has no fake. Write a class that inherits from Port in your tests*",
            "*pytest-doubles wiring*",
            "Port: NoPort",
            "Service.now = print (real default, kept)",
        ]
    )


@pytest.mark.parametrize("use", ["port.size", "port.level", "port.__enter__()"])
def test_should_refuse_any_use_of_a_missing_fake(run: Run, use: str) -> None:
    result = run(f"def test_it(port: Port):\n    assert isinstance(port, Port)\n    {use}")

    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*Port.* was used, but Port has no fake*"])


@pytest.mark.parametrize("use", ["sealed.call()", "sealed()"])
def test_should_refuse_a_port_that_cannot_have_heirs(run: Run, use: str) -> None:
    result = run(f"def test_it(sealed: Sealed):\n    assert not hasattr(sealed, '__len__')\n    {use}")

    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*Sealed.*call* was used, but Sealed has no fake*"])


def test_should_ask_to_choose_between_unrelated_fakes(run: Run) -> None:
    result = run("def test_it(service: Service): ...", fakes=fake("A") + fake("B"))

    result.stdout.fnmatch_lines(["*Port has several fakes (A, B). Ask for one of them in the test signature.*"])


def test_should_prefer_the_common_ancestor_of_variants(run: Run) -> None:
    fakes = fake("Main") + fake("Broken", parent="Main")
    run("def test_it(port: Port): assert port.call() == 'Main'", fakes=fakes).assert_outcomes(passed=1)


def test_should_accept_a_variant_that_repeats_its_port(run: Run) -> None:
    fakes = fake("Main") + fake("Variant", parent="Main, Port")
    run("def test_it(port: Port): assert port.call() == 'Main'", fakes=fakes).assert_outcomes(passed=1)


def test_should_look_for_fakes_in_the_configured_folders(run: Run, pytester: pytest.Pytester) -> None:
    pytester.makeini("[pytest]\ntestpaths = checks\npythonpath = .\ndoubles_fakes = doubles")
    pytester.mkdir("doubles").joinpath("shared.py").write_text("from app import Port\n" + fake("Shared"))

    run("def test_it(port: Port): assert port.call() == 'Shared'").assert_outcomes(passed=1)


def test_should_prefer_the_fake_of_the_test_file(run: Run) -> None:
    test = fake("Own") + "def test_it(port: Port): assert port.call() == 'Own'"
    run(test, fakes=fake("Shared")).assert_outcomes(passed=1)


def test_should_not_use_the_fake_of_another_test_file(run: Run) -> None:
    other = fake("Other") + "def test_other(port: Port): assert port.call() == 'Other'"
    run(
        "def test_it(port: Port): assert port.call() == 'Shared'", test_other=other, fakes=fake("Shared")
    ).assert_outcomes(passed=2)


def test_should_limit_the_fakes_of_a_conftest_to_its_folder(run: Run) -> None:
    result = run(
        "def test_it(port: Port): port.call()",
        inner__conftest=fake("Inner"),
        inner__test_inner="def test_inner(port: Port): assert port.call() == 'Inner'",
    )

    result.assert_outcomes(passed=1, failed=1)


def test_should_let_existing_fixtures_win(run: Run) -> None:
    test = "def test_it(service: Service, tmp_path: Port): assert service == 'mine'; assert tmp_path.exists()"
    run(test, conftest="@pytest.fixture\ndef service(): return 'mine'").assert_outcomes(passed=1)


def test_should_serve_the_fixtures_of_a_conftest(run: Run) -> None:
    conftest = "@pytest.fixture\ndef answer(port: Port): return port.call()"
    run("def test_it(answer): assert answer == 'A'", conftest=conftest, fakes=fake("A")).assert_outcomes(passed=1)


def test_should_serve_test_classes_and_their_fixtures(run: Run) -> None:
    test = """
class TestService:
    @pytest.fixture(autouse=True)
    def prepare(self, port: Port): self.port = port
    def test_it(self, service: Service): assert service.port is self.port
"""
    run(test, fakes=fake("A")).assert_outcomes(passed=1)


def test_should_ask_for_the_type_of_an_argument_without_annotation(run: Run) -> None:
    result = run(
        "def test_it(port): ...",
        inner__conftest="@pytest.fixture\ndef answer(port: Port): return port.call()",
        inner__test_inner="def test_inner(answer): assert answer == 'A'",
        fakes=fake("A"),
    )

    result.assert_outcomes(passed=1, errors=1)
    result.stdout.fnmatch_lines(["*Nothing gives the type of `port`. Annotate it in the test signature.*"])


@pytest.mark.parametrize("arguments", list(permutations(["service: Service", "variant: Variant", "outer: Outer"])))
def test_should_not_depend_on_the_order_of_the_arguments(run: Run, arguments: tuple[str, ...]) -> None:
    test = "from checks.fakes import Variant\nclass Outer:\n    def __init__(self, port: Port): self.port = port\n"
    test += f"def test_it({', '.join(arguments)}): assert service.port is variant and outer.port is variant"
    run(test, fakes=fake("Main") + fake("Variant", parent="Main")).assert_outcomes(passed=1)


def test_should_ask_to_choose_between_two_given_objects(run: Run) -> None:
    fixtures = "@pytest.fixture\ndef one(): return A()\n@pytest.fixture\ndef two(): return A()\n"
    result = run(fake("A") + fixtures + "def test_it(service: Service, one: Port, two: Port): ...")

    result.assert_outcomes(errors=1)
    result.stdout.fnmatch_lines(["*The test provides several Port (A, A). Keep one of them.*"])


def test_should_build_a_fixture_that_needs_the_type_it_provides(run: Run) -> None:
    fixture = "@pytest.fixture\ndef prepared(service: Service) -> Port: return service.port\n"
    test = fixture + "def test_it(prepared: Port): assert prepared.call() == 'A'"
    run(test, fakes=fake("A")).assert_outcomes(passed=1)


def test_should_report_what_a_given_fixture_lacks(run: Run) -> None:
    fixture = "@pytest.fixture\ndef given(absent): ...\n"
    result = run(fixture + "def test_it(request, service: Service, given: Port): ...")

    result.assert_outcomes(errors=1)
    result.stdout.fnmatch_lines(["*fixture 'absent' not found*"])


@pytest.mark.parametrize(
    ("annotation", "shown"),
    [
        (": Color", ": Color"),
        (": Options", ": Options"),
        (": Port | Color", ": app.Port | app.Color"),
        (": list[int]", ": list[int]"),
        ("", ""),
    ],
)
def test_should_not_guess_a_plain_value(run: Run, annotation: str, shown: str) -> None:
    app = f"{APP}\nfrom enum import Enum\nfrom typing import TypedDict\nclass Color(Enum): RED = 1\n"
    app += f"class Options(TypedDict): size: int\nclass Needy:\n    def __init__(self, value{annotation}): ..."
    result = run("def test_it(needy: Needy): ...", app=app)

    result.assert_outcomes(errors=1)
    result.stdout.fnmatch_lines(
        [f"*MissingValue: Needy(value{shown.replace('[', '[[]')}) needs a value. Pass it with*"]
    )


def test_should_only_import_the_files_it_needs(run: Run) -> None:
    run("def test_it(port: Port): port.call()", fakes=fake("A"), unrelated="raise SystemExit").assert_outcomes(passed=1)


def test_should_refuse_wider_scopes(run: Run) -> None:
    test = "@pytest.fixture(scope='module')\ndef wide(port: Port): ...\ndef test_it(wide): ..."
    result = run(test, fakes=fake("A"))

    result.assert_outcomes(errors=1)
    result.stdout.fnmatch_lines(["*ScopeMismatch*"])


def test_should_keep_the_usual_error_for_unknown_fixtures(run: Run) -> None:
    run("def test_it(unknown): ...").stdout.fnmatch_lines(["*fixture 'unknown' not found*"])
    run("def test_it(typo: 'Prot'): ...").stdout.fnmatch_lines(["*fixture 'typo' not found*"])


@pytest.mark.skipif(sys.version_info < (3, 14), reason="annotations are lazy since Python 3.14")
def test_should_read_lazy_annotations(run: Run, pytester: pytest.Pytester) -> None:
    pytester.makepyfile(
        lazy="""
import typing
if typing.TYPE_CHECKING:
    from app import Port
class Lazy:
    def __init__(self, port: typing.Annotated[Port, 'main'] | None = None): self.port = port
"""
    )
    test = "from lazy import Lazy\ndef test_it(lazy: Lazy): assert lazy.port.call() == 'A'"
    run(test, fakes=fake("A")).assert_outcomes(passed=1)


def test_should_not_use_a_real_default_value_of_a_library(run: Run) -> None:
    result = run(
        """
from pluggy import PluginManager
class Host:
    def __init__(self, plugins: PluginManager = PluginManager("real")): self.plugins = plugins
def test_unused(host: Host): ...
def test_used(host: Host): host.plugins.register(1)
"""
    )

    result.assert_outcomes(passed=1, failed=1)
    result.stdout.fnmatch_lines(["*PluginManager.register was used, but PluginManager has no fake*"])


def test_should_not_take_an_installed_library_for_the_project(run: Run, pytester: pytest.Pytester) -> None:
    """`uv run --with` adds a second `site-packages` folder, which `sysconfig` does not know."""
    pytester.makeini("[pytest]\ntestpaths = checks\npythonpath = . overlay/site-packages")
    installed = pytester.mkdir("overlay") / "site-packages"
    installed.mkdir()
    installed.joinpath("library.py").write_text("class Client:\n    def fetch(self): return 'real'")

    result = run(
        """
from library import Client
class Host:
    def __init__(self, client: Client): self.client = client
def test_it(host: Host): host.client.fetch()
"""
    )

    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*Client.fetch was used, but Client has no fake*"])
