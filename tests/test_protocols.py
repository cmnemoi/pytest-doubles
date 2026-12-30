"""A fake does not have to inherit from a `Protocol`: having the right members is enough."""

import pytest

from tests.conftest import Run

APP = """
from typing import Protocol, TypeVar, Generic
T = TypeVar("T")

class User: ...
class Admin(User): ...
class Order: ...

class Users(Protocol):
    def find(self, name: str) -> User | None: ...
    def save(self, item: User) -> None: ...

class Orders(Protocol):
    def find(self, name: str) -> Order | None: ...
    def save(self, item: Order) -> None: ...

class Box(Protocol[T]):
    def get(self) -> list[T]: ...

class Named(Protocol):
    def name(self) -> str: ...

class Sender(Protocol):
    address: str
    async def send(self, body: str) -> None: ...

class Service:
    def __init__(self, users: Users): self.users = users
"""
USERS = """
class FakeUsers:
    def find(self, name: str) -> User | None: return "found"
    def save(self, item: User, twice: bool = False) -> None: ...
    def extra(self): ...
"""


def test_should_find_a_fake_by_its_members(run: Run) -> None:
    result = run("def test_it(service: Service): assert service.users.find('ada') == 'found'", app=APP, fakes=USERS)
    result.assert_outcomes(passed=1)


def test_should_share_it_with_the_test(run: Run) -> None:
    test = "from checks.fakes import FakeUsers\ndef test_it(service: Service, u: FakeUsers): assert service.users is u"
    run(test, app=APP, fakes=USERS).assert_outcomes(passed=1)


def test_should_use_the_variant_asked_in_the_signature(run: Run) -> None:
    fakes = USERS + USERS.replace("FakeUsers", "OtherUsers")
    test = "from checks.fakes import OtherUsers\n"
    test += "def test_it(service: Service, users: OtherUsers): assert service.users is users"
    run(test, app=APP, fakes=fakes).assert_outcomes(passed=1)


def test_should_prefer_an_heir(run: Run) -> None:
    fakes = USERS + "class Heir(Users):\n    def find(self, name): return 'heir'"
    result = run("def test_it(users: Users): assert users.find('ada') == 'heir'", app=APP, fakes=fakes)
    result.assert_outcomes(passed=1)


@pytest.mark.parametrize(
    ("reason", "fake"),
    [
        ("other types", "class F:\n def find(self, name: str) -> Order | None: ...\n def save(self, item: Order): ..."),
        ("missing member", "class F:\n def find(self, name): ..."),
        ("other parameter", "class F:\n def find(self, key): ...\n def save(self, item): ..."),
        ("required extra", "class F:\n def find(self, name): ...\n def save(self, item, now): ..."),
        ("async", "class F:\n async def find(self, name): ...\n def save(self, item): ..."),
        ("not a method", "class F:\n find = 'ada'\n def save(self, item): ..."),
        ("heir of a similar port", "class F(Orders):\n def find(self, name): ...\n def save(self, item): ..."),
    ],
)
def test_should_not_take_a_class_for_a_fake_by_mistake(run: Run, reason: str, fake: str) -> None:
    result = run("def test_it(users: Users): users.find('ada')", app=APP, fakes=fake)

    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(
        ["*Users has no test double*inherits from Users, or has the same members (find, save),*"]
    )


def test_should_find_a_fake_in_a_conftest_with_a_fixture_named_like_a_test(run: Run) -> None:
    conftest = f"{USERS}\n@pytest.fixture\ndef test_client(): ..."
    result = run("def test_it(service: Service): assert service.users.find('ada')", app=APP, conftest=conftest)
    result.assert_outcomes(passed=1)


def test_should_not_import_a_file_whose_functions_have_the_same_names(run: Run) -> None:
    result = run(
        "def test_it(service: Service): assert service.users.find('ada')",
        app=APP,
        fakes=USERS,
        helpers="raise RuntimeError\ndef find(self, name): ...",
    )
    result.assert_outcomes(passed=1)


def test_should_accept_untyped_fakes_and_wider_parameters(run: Run) -> None:
    fakes = "class F:\n def find(self, name) -> Admin | None: return 1\n def save(self, item: User | Order): ..."
    run("def test_it(users: Users): assert users.find('ada')", app=APP, fakes=fakes).assert_outcomes(passed=1)


@pytest.mark.parametrize(
    "save",
    ["def save(self, *args, **options): ...", "def save(self, item: 'NotImported'): ..."],
)
def test_should_accept_a_fake_when_in_doubt(run: Run, save: str) -> None:
    fakes = f"class F:\n def find(self, name): return 'found'\n {save}"
    run("def test_it(users: Users): assert users.find('ada')", app=APP, fakes=fakes).assert_outcomes(passed=1)


def test_should_compare_only_the_types_that_are_written(run: Run) -> None:
    app = f"{APP}\nclass Loose(Protocol):\n def find(self, name: str, age: int): ...\n"
    fakes = "class F:\n def find(self, name: str, age) -> User: return 'found'"
    run("def test_it(loose: Loose): assert loose.find('ada', 36)", app=app, fakes=fakes).assert_outcomes(passed=1)


@pytest.mark.parametrize(
    ("port", "double"), [("Any", "User"), ("User", "Any"), ("T", "User"), ("User", "T"), ("User | None", "Any")]
)
def test_should_accept_any_type_where_one_side_does_not_choose(run: Run, port: str, double: str) -> None:
    app = f"{APP}\nfrom typing import Any\nclass Open(Protocol):\n def swap(self, item: {port}) -> {port}: ...\n"
    fakes = f"class F:\n def swap(self, item: {double}) -> {double}: return item"
    run("def test_it(open: Open): assert open.swap(1) == 1", app=app, fakes=fakes).assert_outcomes(passed=1)


def test_should_accept_a_static_method(run: Run) -> None:
    fakes = "class F:\n find = staticmethod(lambda name: name)\n def save(self, item): ..."
    run("def test_it(users: Users): assert users.find('ada') == 'ada'", app=APP, fakes=fakes).assert_outcomes(passed=1)


def test_should_accept_a_type_that_is_not_a_class(run: Run) -> None:
    fakes = "from typing import Literal\nclass F:\n def name(self) -> Literal['ada']: return 'ada'"
    run("def test_it(named: Named): assert named.name()", app=APP, fakes=fakes).assert_outcomes(passed=1)


def test_should_name_the_type_arguments_of_a_missing_fake(run: Run) -> None:
    result = run("def test_it(box: Box[User]): box.get()", app=APP)

    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*Box.get was used, but Box[[]User] has no test double*"])


def test_should_compare_type_arguments(run: Run) -> None:
    fakes = "class U:\n def get(self) -> list[User]: return 'u'\nclass O:\n def get(self) -> list[Order]: return 'o'"
    test = "def test_it(u: Box[User], o: Box[Order]): assert (u.get(), o.get()) == ('u', 'o')"
    run(test, app=APP, fakes=fakes).assert_outcomes(passed=1)


@pytest.mark.parametrize("declared", ["address = 'me'", "address: str", "def __init__(self): self.address = 'me'"])
def test_should_see_an_attribute_however_it_is_declared(run: Run, declared: str) -> None:
    fakes = f"class F:\n {declared}\n async def send(self, body): ..."
    run("def test_it(sender: Sender): assert 'F' in repr(sender)", app=APP, fakes=fakes).assert_outcomes(passed=1)


@pytest.mark.parametrize("declared", ["pass", "def __init__(self): self.name = 'me'"])
def test_should_notice_a_missing_attribute(run: Run, declared: str) -> None:
    fakes = f"class F:\n {declared}\n async def send(self, body): ..."
    result = run("def test_it(sender: Sender): sender.address", app=APP, fakes=fakes)

    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*Sender.address was used, but Sender has no test double*"])


def test_should_see_attributes_set_by_the_constructor(run: Run) -> None:
    fakes = "class F:\n def __init__(self): self.address = 'me'\n async def send(self, body: str) -> None: ..."
    run("def test_it(sender: Sender): assert sender.address == 'me'", app=APP, fakes=fakes).assert_outcomes(passed=1)


def test_should_not_take_a_protocol_of_the_tests_for_its_own_double(run: Run) -> None:
    ports = "from typing import Protocol\nclass Finder(Protocol):\n    def find(self): ...\n"
    ports += (
        "class Better(Finder, Protocol): ...\nclass Shop:\n    def __init__(self, finder: Finder): self.finder = finder"
    )
    result = run("from checks.ports import *\ndef test_it(shop: Shop): shop.finder.find()", ports=ports)
    result.stdout.fnmatch_lines(["*Finder.find was used, but Finder has no test double*"])


@pytest.mark.parametrize(
    ("line", "error"),
    [("raise OSError('no')", "OSError"), ("pytest.skip('no', allow_module_level=True)", "Skipped")],
)
def test_should_ignore_the_files_that_cannot_be_imported(run: Run, line: str, error: str) -> None:
    other = f"{line}\nclass Other:\n    def find(self, name): ..."
    test = "def test_it(service: Service): assert service.users.find('ada')"

    run(test, app=APP, fakes=USERS, first=other, second=other).assert_outcomes(passed=1)
    result = run(test, app=APP, fakes="", first=other, second=other)

    result.assert_outcomes(failed=1)
    reason = f"may hold one, but its import fails: {error}: no"
    result.stdout.fnmatch_lines([f"*first.py {reason}", f"*second.py {reason}"])
