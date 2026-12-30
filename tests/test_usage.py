"""How pytest-doubles is used, on the application of the `examples` folder."""

import sys
import threading
from pathlib import Path
from types import ModuleType
from typing import Annotated, Any

import pytest
from shop.adapters import SystemClock
from shop.lazy import Reminder
from shop.ports import Clock, Mailer
from shop.services import Accounts, Archive, Chicken, Holder, Order, Policy, SignUp, User, Worker, create_app

from pytest_doubles import DoublesError, MissingValue, Wire
from tests.doubles.test_doubles import BrokenMailer, FakeClock, FakeMailer, InMemoryRepository, InMemoryUsers


def test_should_share_the_same_fakes_in_the_whole_graph(sign_up: SignUp, clock: FakeClock, mailer: FakeMailer) -> None:
    clock.advance(days=400)

    assert sign_up.execute("ada") == 2025
    assert mailer.sent == [("ada", 2025)]


def test_should_start_each_test_with_new_fakes(clock: FakeClock, mailer: FakeMailer) -> None:
    assert (clock.now().year, mailer.sent) == (2024, [])


def test_should_use_the_variant_asked_in_the_signature(sign_up: SignUp, mailer: BrokenMailer) -> None:
    with pytest.raises(ConnectionError):
        sign_up.execute("ada")


def test_should_use_the_real_implementation_when_asked(worker: Worker, clock: SystemClock) -> None:
    assert worker.clocks[0] is clock


def test_should_replace_real_default_values(worker: Worker, clock: FakeClock) -> None:
    assert worker.clocks == [clock, clock, clock]


def test_should_keep_default_values_of_concrete_classes(worker: Worker) -> None:
    assert worker.policy.retries == 5


@pytest.fixture
def patient() -> Policy:
    return Policy(retries=99)


def test_should_replace_the_default_value_of_a_concrete_class_when_asked(worker: Worker, patient: Policy) -> None:
    assert worker.policy is patient


def test_should_not_need_a_fake_that_is_never_used(sign_up: SignUp) -> None:
    sign_up.execute("ada")


def test_should_keep_constants_of_a_port_without_fake(sign_up: SignUp) -> None:
    assert sign_up.payments.CURRENCY == "EUR"


def test_should_read_imports_made_for_type_checkers(reminder: Reminder, clock: FakeClock) -> None:
    assert reminder.clock is clock


def test_should_prefer_the_fake_of_the_same_type(accounts: Accounts, users: InMemoryUsers) -> None:
    assert accounts.users is users


def test_should_specialize_a_generic_fake(accounts: Accounts, orders: InMemoryRepository[Order]) -> None:
    orders.add(Order(1))
    assert accounts.orders.all() == [Order(1)]
    assert accounts.users.all() == []


def test_should_follow_the_type_of_a_generic_service(archive: Archive[User], users: InMemoryUsers) -> None:
    assert archive.items is users


@pytest.fixture
def welcomed(sign_up: SignUp) -> str:
    sign_up.execute("ada")
    return "ada"


@pytest.fixture
def busy_mailer(sign_up: SignUp, mailer: FakeMailer) -> FakeMailer:
    sign_up.execute("bob")
    return mailer


def test_should_build_the_types_a_fixture_asks_for(welcomed: str, mailer: FakeMailer) -> None:
    assert mailer.sent == [("ada", 2024)]


def test_should_accept_a_fixture_that_prepares_a_fake(busy_mailer: FakeMailer, sign_up: SignUp) -> None:
    assert sign_up.mailer is busy_mailer
    assert busy_mailer.sent == [("bob", 2024)]


@pytest.fixture
def broken_mailer() -> Mailer:
    return BrokenMailer(FakeClock())


def test_should_give_the_fixture_to_the_code(sign_up: SignUp, broken_mailer: Mailer) -> None:
    assert sign_up.mailer is broken_mailer


@pytest.mark.parametrize("clock", [FakeClock(), SystemClock()])
def test_should_give_the_parameter_to_the_code(worker: Worker, clock: FakeClock | SystemClock) -> None:
    assert isinstance(worker.clocks[0], FakeClock | SystemClock)


@pytest.mark.parametrize("ticking", [FakeClock()])
def test_should_give_a_typed_parameter_to_the_code(worker: Worker, ticking: FakeClock) -> None:
    assert worker.clocks[0] is ticking


def test_should_call_a_function_with_its_dependencies(wire: Wire, sign_up: SignUp) -> None:
    assert wire(create_app, debug=True) == {"sign_up": sign_up, "debug": True}


def test_should_fill_the_arguments_that_follow_a_given_one(wire: Wire, clock: FakeClock) -> None:
    def read(place: str, clock: Clock) -> tuple[str, Clock]:
        return place, clock

    assert wire(read, place="Amiens") == ("Amiens", clock)


def test_should_call_a_class_with_the_fake_asked_in_the_signature(wire: Wire, mailer: BrokenMailer) -> None:
    assert wire(SignUp).mailer is mailer


def test_should_call_a_generic_class_with_its_dependencies(wire: Wire, users: InMemoryUsers) -> None:
    assert wire(Archive[User]).items is users


def test_should_see_through_annotated(wire: Wire, clock: FakeClock) -> None:
    def read(source: Annotated[Clock, "main"]) -> Clock:
        return source

    assert wire(read) is clock


def test_should_replace_a_bare_type_variable(holder: Holder[Clock], clock: FakeClock) -> None:
    assert holder.held is clock


def test_should_report_an_unknown_type_of_generated_code(wire: Wire, monkeypatch: pytest.MonkeyPatch) -> None:
    generated = ModuleType("generated")
    monkeypatch.setitem(sys.modules, "generated", generated)
    exec("def build(port: 'Unknown'): ...", vars(generated))

    with pytest.raises(MissingValue, match="nothing defines `Unknown`"):
        wire(vars(generated)["build"])


def test_should_report_an_unknown_type_of_a_compiled_module(
    wire: Wire, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    compiled = ModuleType("compiled")
    compiled.__file__ = str(tmp_path / "compiled.so")
    tmp_path.joinpath("compiled.so").write_bytes(b"\x7fELF\x00")
    monkeypatch.setitem(sys.modules, "compiled", compiled)
    exec("def build(port: 'Unknown'): ...", vars(compiled))

    with pytest.raises(MissingValue, match="nothing defines `Unknown`"):
        wire(vars(compiled)["build"])


def test_should_report_an_unknown_type_of_a_function_without_module(wire: Wire) -> None:
    scope: dict[str, Any] = {"__name__": "never_imported"}
    exec("def build(port: 'Unknown'): ...", scope)

    with pytest.raises(MissingValue, match="nothing defines `Unknown`"):
        wire(scope["build"])


def test_should_use_a_dummy_for_a_class_of_generated_code(wire: Wire, monkeypatch: pytest.MonkeyPatch) -> None:
    generated = ModuleType("generated")
    monkeypatch.setitem(sys.modules, "generated", generated)
    exec("class Client:\n    def fetch(self): ...\ndef build(client: Client): return client", vars(generated))

    assert "DummyClient" in repr(wire(vars(generated)["build"]))


def test_should_read_the_parameters_of_new(wire: Wire, clock: FakeClock) -> None:
    class Stamp:
        def __new__(cls, source: Clock) -> Clock:  # type: ignore[misc]
            return source

    assert wire(Stamp) is clock


def test_should_tell_which_value_is_missing(wire: Wire) -> None:
    with pytest.raises(MissingValue, match=r"create_app\(debug: bool\) needs a value"):
        wire(create_app)


def test_should_explain_circular_dependencies(wire: Wire) -> None:
    def cook(chicken: Chicken) -> None: ...

    with pytest.raises(DoublesError, match="Circular dependency: cook -> Chicken -> Egg -> Chicken"):
        wire(cook)


def test_should_work_in_other_threads(sign_up: SignUp, mailer: FakeMailer) -> None:
    thread = threading.Thread(target=sign_up.execute, args=("ada",))
    thread.start()
    thread.join()

    assert mailer.sent == [("ada", 2024)]


@pytest.mark.asyncio
async def test_should_work_in_async_tests(sign_up: SignUp, mailer: FakeMailer) -> None:
    sign_up.execute("ada")
    assert mailer.sent == [("ada", 2024)]
