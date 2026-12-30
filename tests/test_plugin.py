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


def test_should_let_the_code_keep_what_it_never_calls(run: Run) -> None:
    app = f"""{APP}
class OnlyOnInstances:
    def __get__(self, instance, owner):
        if instance is None: raise AttributeError
class Rich(Port):
    class Kind: SMALL = "small"
    manager = OnlyOnInstances()
class Listener:
    def __init__(self, rich: Rich): self.rich, self.callback, self.kind = rich, rich.call, rich.Kind.SMALL
"""
    test = "def test_it(listener: Listener):\n    assert isinstance(listener.rich, Rich) and listener.kind == 'small'"
    test += "\n    assert 'pytest_doubles._dummies.DummyRich' in repr(listener.rich)"
    run(test, app=app).assert_outcomes(passed=1)


def test_should_describe_its_option(pytester: pytest.Pytester) -> None:
    result = pytester.runpytest_inprocess("-p", "no:asyncio", "--help")

    result.stdout.fnmatch_lines(["*doubles_paths (paths):", "  * folders where doubles are written*"])


def test_should_only_offer_the_arguments_as_fixtures(run: Run, pytester: pytest.Pytester) -> None:
    run("def test_it(service: Service) -> Service: ...")
    result = pytester.runpytest_inprocess("-p", "no:asyncio", "--fixtures")

    result.stdout.re_match_lines([r"service.*"])
    result.stdout.no_re_match_line(r"return\b.*")


def test_should_fail_even_if_the_code_hides_the_missing_fake(run: Run) -> None:
    result = run("def test_it(service: Service): assert service.run() == 'hidden'")

    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(
        [
            "Port.call was used, but Port has no test double. Write a class that inherits from Port in your tests*",
            "*pytest-doubles wiring*",
            "Port: DummyPort",
            "Service.now = print (real default, kept)",
        ]
    )


def test_should_report_a_default_value_without_name(run: Run) -> None:
    result = run(
        """
from functools import partial
class Printer:
    def __init__(self, write=partial(print, end="")): ...
def test_it(printer: Printer): assert False
"""
    )

    result.stdout.fnmatch_lines(["Printer.write = functools.partial(<built-in function print>, end='') (real default*"])


@pytest.mark.parametrize(
    ("use", "member"), [("port.size", "size"), ("port.level", "level"), ("port.__enter__()", "__enter__")]
)
def test_should_refuse_any_use_of_a_missing_fake(run: Run, use: str, member: str) -> None:
    result = run(f"def test_it(port: Port):\n    assert isinstance(port, Port)\n    {use}")

    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines([f"*Port.{member} was used, but Port has no test double*"])


@pytest.mark.parametrize(
    "source", [b"class FakePort(Port): 1size", b"# coding: latin-1\nPort = '\xe9'", b"Port = '\xff'"]
)
def test_should_ignore_the_files_that_python_cannot_read(run: Run, pytester: pytest.Pytester, source: bytes) -> None:
    pytester.mkpydir("checks/broken").joinpath("port.py").write_bytes(source)
    fakes = "class FakePort(Port):\n    size = 1\n    def call(self): ...\n    def __enter__(self): ..."

    run("def test_it(service: Service): assert service.port.size == 1", fakes=fakes).assert_outcomes(passed=1)


@pytest.mark.parametrize("quotes", ['"""', "'''"])
def test_should_find_the_doubles_of_a_file_that_quotes_a_test(run: Run, quotes: str) -> None:
    fakes = f"{quotes}\ndef test_example(port): ...\n{quotes}\nclass FakePort(Port):\n    size = 1\n"
    fakes += "    def call(self): ...\n    def __enter__(self): ..."

    run("def test_it(service: Service): assert service.port.size == 1", fakes=fakes).assert_outcomes(passed=1)


def test_should_ignore_the_doubles_of_a_file_that_quotes_a_test_and_holds_another(run: Run) -> None:
    other = '"""\ndef test_example(port): ...\n"""\ndef test_other(): ...\n'
    other += "class OtherPort(Port):\n    size = 1\n    def call(self): ...\n    def __enter__(self): ..."

    result = run("def test_it(port: Port): port.call()", test_other=other)

    result.assert_outcomes(passed=1, failed=1)
    result.stdout.fnmatch_lines(["*Port has no test double*"])


def test_should_follow_each_branch_of_heirs(run: Run) -> None:
    middle = "class {0}Port(Port):\n    @abstractmethod\n    def close(self): ..."
    fake = "from checks.a import FirstPort\nclass FakePort(FirstPort):\n    size = 1\n    def call(self): ...\n"
    fake += "    def __enter__(self): ...\n    def close(self): ..."
    files = {"a": middle.format("First"), "b": middle.format("Second"), "c": fake}

    run("def test_it(port: Port): assert port.size == 1", **files).assert_outcomes(passed=1)


def test_should_refuse_an_object_that_acts_as_a_method(run: Run) -> None:
    app = f"{APP}\nclass Shout:\n    def __call__(self): return 'real'\nclass Loud(Port):\n    shout = Shout()"
    result = run("def test_it(loud: Loud): loud.shout()", app=app)

    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*Loud.shout was used, but Loud has no test double*"])


@pytest.mark.parametrize(("use", "message"), [("sealed.call()", "Sealed.call"), ("sealed()", "Sealed.__call__")])
def test_should_refuse_a_port_that_cannot_have_heirs(run: Run, use: str, message: str) -> None:
    test = "def test_it(sealed: Sealed):\n    with pytest.raises(AttributeError, match='__len__'): sealed.__len__"
    result = run(f"{test}\n    {use}")

    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines([f"*{message} was used, but Sealed has no test double*"])


def test_should_ask_to_choose_between_unrelated_fakes_only_when_the_code_needs_one(run: Run) -> None:
    test = "def test_unused(service: Service): assert isinstance(service.port, Port)\n"
    test += "def test_used(service: Service): assert service.run() == 'hidden'"

    result = run(test, fakes=fake("A") + fake("B"))

    result.assert_outcomes(passed=1, failed=1)
    message = (
        "Port.call was used, but Port has several test doubles (A, B). Ask for one of them in the test signature, "
    )
    result.stdout.fnmatch_lines([f"{message}or let the others inherit from the one to use by default."])


def test_should_name_the_right_port_when_several_ones_have_several_fakes(run: Run) -> None:
    app = f"{APP}\nclass Door(ABC):\n    @abstractmethod\n    def open(self): ...\n"
    app += "class House:\n    def __init__(self, port: Port, door: Door): self.port, self.door = port, door"
    doors = "\n".join(f"class {name}(Door):\n    def open(self): ..." for name in ("Red", "Blue"))

    result = run("def test_it(house: House): house.door.open()", app=app, fakes=f"{fake('A')}{fake('B')}\n{doors}")

    result.stdout.fnmatch_lines(["*Door.open was used, but Door has several test doubles (Blue, Red)*"])


def test_should_ask_to_choose_at_once_when_the_test_asks_for_the_port(run: Run) -> None:
    result = run("def test_it(port: Port): ...", fakes=fake("A") + fake("B"))

    result.assert_outcomes(errors=1)
    result.stdout.fnmatch_lines(["*Port has several test doubles (A, B). Ask for one of them in the test signature,*"])


def test_should_not_keep_a_real_default_when_several_fakes_could_replace_it(run: Run) -> None:
    app = "class Rates:\n    def load(self): return 'real'\n"
    app += "class Shop:\n    def __init__(self, rates: Rates = Rates()): self.rates = rates"
    fakes = "class A(Rates): ...\nclass B(Rates): ..."
    test = "def test_unused(shop: Shop): ...\ndef test_used(shop: Shop): shop.rates.load()"

    result = run(test, app=app, fakes=fakes)

    result.assert_outcomes(passed=1, failed=1)
    result.stdout.fnmatch_lines(["*Rates.load was used, but Rates has several test doubles (A, B)*"])


def test_should_prefer_the_common_ancestor_of_variants(run: Run) -> None:
    fakes = fake("Main") + fake("Broken", parent="Main")
    run("def test_it(port: Port): assert port.call() == 'Main'", fakes=fakes).assert_outcomes(passed=1)


def test_should_accept_a_variant_that_repeats_its_port(run: Run) -> None:
    fakes = fake("Main") + fake("Variant", parent="Main, Port")
    run("def test_it(port: Port): assert port.call() == 'Main'", fakes=fakes).assert_outcomes(passed=1)


def test_should_look_for_fakes_in_the_configured_folders(run: Run, pytester: pytest.Pytester) -> None:
    pytester.makeini("[pytest]\ntestpaths = checks\npythonpath = .\ndoubles_paths = doubles")
    pytester.mkdir("doubles").joinpath("shared.py").write_text("from app import Port\n" + fake("Shared"))

    run("def test_it(port: Port): assert port.call() == 'Shared'").assert_outcomes(passed=1)


def test_should_look_for_fakes_in_the_tests_folder_by_default(pytester: pytest.Pytester) -> None:
    pytester.makepyfile(app=APP)
    # Without `__init__.py`: a package named "tests" is already loaded in this process.
    tests = pytester.mkdir("tests")
    tests.joinpath("fakes.py").write_text("from app import Port\n" + fake("A"))
    tests.joinpath("test_it.py").write_text("from app import *\ndef test_it(port: Port): assert port.call() == 'A'")

    result = pytester.runpytest_inprocess("-p", "no:asyncio", "-o", "pythonpath=.")

    result.assert_outcomes(passed=1)


def test_should_not_take_the_real_code_for_doubles(run: Run, pytester: pytest.Pytester) -> None:
    pytester.makeini("[pytest]\ntestpaths = .\npythonpath = .")

    result = run("def test_it(port: Port): port.call()", app=APP + fake("Real"))

    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*Port has no test double*"])


def test_should_load_the_fake_rather_than_a_file_of_the_same_name(run: Run, pytester: pytest.Pytester) -> None:
    pytester.makeini("[pytest]\ntestpaths = checks\npythonpath = .\ndoubles_paths = doubles")
    pytester.makepyfile(shared="raise SystemExit")
    folder = pytester.mkdir("doubles")
    folder.joinpath("shared.py").write_text("from app import Port\n" + fake("Shared"))
    folder.joinpath("other.py").write_text("from app import Port\nclass Partial(Port): ...")
    test = f"import sys\ndef test_it(port: Port): assert sys.path.count({str(folder)!r}) == 1"

    run(test).assert_outcomes(passed=1)


@pytest.mark.parametrize(
    "fakes",
    [
        {"shop/fakes": "import app\n" + fake("Found", parent="app.Port")},
        {"shop/__init__": "from app import Port as Boundary\n" + fake("Found", parent="Boundary")},
        {
            "shop/base": "class Base(Port):\n    size = 1",
            "shop/heir": "from checks.shop.base import Base\n" + fake("Found", parent="Base"),
        },
        {
            "shop/fakes": "import app\nfrom collections import namedtuple\n"
            + "class Row(namedtuple('Row', 'size')): ...\n"
            + fake("Port", parent="app.Port").replace('return "Port"', 'return "Found"'),
        },
    ],
    ids=[
        "attribute of a module",
        "alias in a package",
        "through a parent in another file",
        "same name as its port",
    ],
)
def test_should_find_an_heir_wherever_it_is_written(run: Run, fakes: dict[str, str]) -> None:
    run("def test_it(port: Port): assert port.call() == 'Found'", **fakes).assert_outcomes(passed=1)


def test_should_ignore_the_class_that_a_decorator_replaced(run: Run) -> None:
    """`@dataclass(slots=True)` returns a new class, and the first one stays an heir of the port for a while."""
    doubles = f"from dataclasses import dataclass\n{fake('A')}\nreplaced = [A]\nA = dataclass(slots=True)(A)"
    run("def test_it(port: Port): assert port.call() == 'A'", doubles=doubles).assert_outcomes(passed=1)


def test_should_not_load_a_fake_twice(run: Run) -> None:
    """`conftest.py` loads the file under another name than the plugin would."""
    conftest = "import sys, pathlib\nsys.path.insert(0, str(pathlib.Path(__file__).parent))\nimport fakes"
    test = "import fakes\ndef test_it(port: Port): assert type(port) is fakes.A"
    run(test, conftest=conftest, fakes=fake("A")).assert_outcomes(passed=1)


@pytest.mark.parametrize(
    "unusable",
    [
        "class Partial(Port):\n    size = 1\n",
        "def test_first():\n    class Local(Port):\n        size = 1\n        def call(self): return 'Local'\n"
        "        def __enter__(self): ...\n    Port.kept = Local\n",
    ],
    ids=["abstract", "inside a function"],
)
def test_should_not_use_a_class_that_is_not_a_fake(run: Run, unusable: str) -> None:
    result = run(f"{unusable}def test_it(port: Port): port.call()")

    assert result.parseoutcomes()["failed"] == 1
    result.stdout.fnmatch_lines(["*Port has no test double*"])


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
    test = "def test_it(tmp_path: Port, service: Service): assert service == 'mine'; assert tmp_path.exists()"
    run(test, conftest="@pytest.fixture\ndef service(): return 'mine'").assert_outcomes(passed=1)


def test_should_not_care_about_the_fixtures_of_another_folder(run: Run, pytester: pytest.Pytester) -> None:
    pytester.makeini("[pytest]\ntestpaths = checks others\npythonpath = .")
    pytester.mkdir("others").joinpath("conftest.py").write_text(
        "import pytest\n@pytest.fixture\ndef service(): return 'theirs'"
    )
    run("def test_it(service: Service): assert isinstance(service, Service)").assert_outcomes(passed=1)


def test_should_accept_a_plugin_that_lists_unknown_names(run: Run) -> None:
    conftest = "class Odd:\n    def __dir__(self): return ['ghost']\n"
    conftest += "def pytest_configure(config): config.pluginmanager.register(Odd())"
    run("def test_it(service: Service): ...", conftest=conftest).assert_outcomes(passed=1)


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


SMTP = f"""{APP}
class Smtp:
    timeout: int
    def __init__(self, host: str): self.host, self._secret = host, host
    def send(self): ...
class Shop:
    def __init__(self, smtp: Smtp): self.smtp = smtp
"""


def test_should_not_need_the_value_of_an_object_that_is_never_used(run: Run) -> None:
    run(
        "def test_it(shop: Shop): assert isinstance(shop.smtp, Smtp) and not hasattr(shop.smtp, '_secret')", app=SMTP
    ).assert_outcomes(passed=1)


def test_should_be_able_to_compare_and_print_an_object_that_lacks_a_value(run: Run) -> None:
    app = f"{APP}\nfrom dataclasses import dataclass\n@dataclass\nclass Smtp:\n    host: str\n"
    app += "@dataclass\nclass Shop:\n    smtp: Smtp"
    test = "def test_it(shop: Shop): assert shop == shop and 'Smtp' in repr(shop) and {shop.smtp} == {shop.smtp}"
    run(test, app=app).assert_outcomes(passed=1)


@pytest.mark.parametrize("arguments", ["shop: Shop, smtp: Smtp", "smtp: Smtp, shop: Shop"])
def test_should_need_the_value_of_an_object_that_the_test_asks_for(run: Run, arguments: str) -> None:
    result = run(f"def test_it({arguments}): ...", app=SMTP)

    result.assert_outcomes(errors=1)
    result.stdout.fnmatch_lines(["*MissingValue: Smtp(host: str) needs a value.*"])


@pytest.mark.parametrize("member", ["send()", "host", "timeout"])
def test_should_ask_for_the_value_once_the_object_is_used(run: Run, member: str) -> None:
    result = run(f"def test_it(shop: Shop): shop.smtp.{member}", app=SMTP)

    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(
        [f"*Smtp.{member.removesuffix('()')} was used, but Smtp(host: str) needs a value. Pass it with*"]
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
    test = "from pluggy import PluginManager\ndef test_it(library: PluginManager): ..."
    run(test).stdout.fnmatch_lines(["*fixture 'library' not found*"])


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
    result.stdout.fnmatch_lines(["*PluginManager.register was used, but PluginManager has no test double*"])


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
    result.stdout.fnmatch_lines(["*Client.fetch was used, but Client has no test double*"])


LAZY = "from __future__ import annotations"
UNREADABLE_IMPORTS = """
import typing
if typing.TYPE_CHECKING:
    from _typeshed import SupportsRead
    from nowhere import Missing
    from app import Ghost, Port
    Alias = list[Missing]
"""


def test_should_only_leave_out_the_annotations_that_it_cannot_read(run: Run, pytester: pytest.Pytester) -> None:
    source = "class Reader:\n    def __init__(self, port: Port, source: SupportsRead = None, other: Alias = None):"
    pytester.makepyfile(reader=f"{LAZY}{UNREADABLE_IMPORTS}\n{source} self.port = port")

    test = "from reader import Reader\ndef test_it(reader: Reader): assert reader.port.call() == 'A'"

    run(test, fakes=fake("A")).assert_outcomes(passed=1)


def test_should_not_wake_up_the_lazy_objects_of_a_file(run: Run) -> None:
    """The `settings` of Django read their configuration as soon as `isinstance` looks at them."""
    app = "from typing import Protocol\nclass Lazy:\n    @property\n    def __class__(self): raise OSError\n"
    app += "settings = Lazy()\nclass Port(Protocol):\n    def call(self): ..."
    fakes = "class Fake:\n    def call(self): return 'A'"
    test = "def test_it(port: Port): assert port.call() == 'A'"
    run(test, app=app, fakes=fakes, conftest="").assert_outcomes(passed=1)


def test_should_accept_a_port_with_a_metaclass_among_its_heirs(run: Run) -> None:
    app = f"{APP}\nclass Meta(type, Port): ..."
    run("def test_it(port: Port): assert port.call() == 'A'", app=app, fakes=fake("A")).assert_outcomes(passed=1)


@pytest.mark.parametrize(
    ("line", "annotation"),
    [
        ("from .ports import Absent, Clock", "Clock"),
        ("from .ports import Clock as Watch", "Watch"),
        ("import checks.ports", "checks.ports.Clock"),
        ("import checks.ports as ports", "ports.Clock"),
        ("Watch = Port | None", "Watch"),
        ("from .ports import Clock", "typing.Annotated['Clock', 'main']"),
    ],
)
def test_should_read_what_is_defined_for_type_checkers(run: Run, line: str, annotation: str) -> None:
    reader = f"import typing\nif typing.TYPE_CHECKING:\n    {line}\n"
    reader += f"class Reader:\n    def __init__(self, port: {annotation!r}, other: 'Unknown' = None): self.port = port"
    ports = "class Clock(Port): ..."
    fakes = f"from checks.ports import Clock\n{fake('A', 'Clock')}"
    test = "from checks.reader import Reader\ndef test_it(wire): assert wire(Reader).port.call() == 'A'"

    run(test, ports=ports, fakes=fakes, reader=reader).assert_outcomes(passed=1)


def test_should_say_which_name_it_cannot_read(run: Run, pytester: pytest.Pytester) -> None:
    pytester.makepyfile(
        reader=f"{LAZY}{UNREADABLE_IMPORTS}\nclass Reader:\n    def __init__(self, missing: Missing): ..."
    )

    result = run("from reader import Reader\ndef test_it(reader: Reader): ...")

    result.stdout.fnmatch_lines(["*Reader(missing: Missing) needs a value, because nothing defines `Missing`*"])


def test_should_leave_the_unreadable_arguments_of_a_test_to_pytest(run: Run) -> None:
    test = f"{UNREADABLE_IMPORTS}\n@pytest.fixture\ndef number(): return 1\n"
    test += "def test_it(number: 'Missing', port: Port): assert (number, port.call()) == (1, 'A')"

    run(test, fakes=fake("A")).assert_outcomes(passed=1)


def test_should_only_import_what_an_annotation_needs(run: Run, pytester: pytest.Pytester) -> None:
    pytester.makepyfile(slow="raise SystemExit('imported for nothing')")
    pytester.makepyfile(
        reader="""
from __future__ import annotations
import typing
if typing.TYPE_CHECKING:
    import slow
    from app import Port
class Reader:
    def __init__(self, port: Port): ...
"""
    )
    run("from reader import Reader\ndef test_it(reader: Reader): ...").assert_outcomes(passed=1)


def test_should_build_a_named_tuple(run: Run, pytester: pytest.Pytester) -> None:
    pytester.makepyfile(
        tuples="""
from __future__ import annotations
from typing import NamedTuple
from app import Port
class Pair(NamedTuple):
    port: Port
"""
    )
    test = "from tuples import Pair\ndef test_it(pair: Pair): assert pair.port.call() == 'A'"
    run(test, fakes=fake("A")).assert_outcomes(passed=1)


def test_should_build_a_class_without_signature(run: Run) -> None:
    app = "class Refused(Exception): ...\nclass Shop:\n    def __init__(self, error: Refused): self.error = error"
    run("def test_it(shop: Shop): assert not shop.error.args", app=app).assert_outcomes(passed=1)


SINGLETONS = {
    "metaclass": "class Once(type):\n    def __call__(cls, *args, **kwargs): return super().__call__(*args, **kwargs)\n"
    "class Single(metaclass=Once):",
    "new": "class Single:\n    def __new__(cls, *args, **kwargs): return super().__new__(cls)",
}


@pytest.mark.parametrize("kind", SINGLETONS)
def test_should_read_the_constructor_of_a_singleton(run: Run, kind: str) -> None:
    app = f"{APP}\n{SINGLETONS[kind]}\n    def __init__(self, port: Port): self.port = port"
    test = "def test_it(single: Single): assert single.port.call() == 'A'"
    run(test, app=app, fakes=fake("A")).assert_outcomes(passed=1)


def test_should_read_what_a_constructor_passes_to_its_parent(run: Run) -> None:
    app = """
class Clock: ...
class Base:
    def __init__(self, clock: Clock, name: str = "base"): self.clock, self.name = clock, name
class Middle(Base):
    def __init__(self, name: str = "middle", *args, **kwargs): super().__init__(*args, name=name, **kwargs)
class Child(Middle):
    def __init__(self, *args, **kwargs): super().__init__(*args, **kwargs)
class Alone(Base):
    def __init__(self, **options): self.options = options
"""
    test = "def test_it(child: Child, clock: Clock, alone: Alone):\n"
    test += "    assert (child.clock, child.name, alone.options) == (clock, 'middle', {})"
    run(test, app=app).assert_outcomes(passed=1)


def test_should_take_a_metaclass_for_a_plain_value(run: Run) -> None:
    app = "class Meta(type): ...\nclass Registry:\n    def __init__(self, meta: Meta): ..."
    result = run("def test_it(registry: Registry): ...", app=app)
    result.stdout.fnmatch_lines(["*Registry(meta: Meta) needs a value.*"])
