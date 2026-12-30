"""A test may ask for a mock: `mailer: Mock` stands for the `mailer` of the code under test."""

from unittest.mock import Mock

import pytest
from shop.ports import Clock
from shop.services import Holder, SignUp

from pytest_doubles import Wire
from tests.conftest import Run

APP = """
from abc import ABC, abstractmethod
class Port(ABC):
    @abstractmethod
    def call(self, size: int) -> int: ...
    @abstractmethod
    async def wait(self): ...
class Service:
    def __init__(self, port: Port): self.port = port
class Outer:
    def __init__(self, service: Service, other: Port): self.service, self.other = service, other
"""

TWO_FAKES = "\n".join(
    f"class {name}(Port):\n    def call(self, size): return 0\n    async def wait(self): ..." for name in ("A", "B")
)


def test_should_give_the_mock_to_the_code(sign_up: SignUp, mailer: Mock) -> None:
    sign_up.execute("ada")

    mailer.send.assert_called_once_with("ada")


@pytest.mark.parametrize("kind", ["Mock", "MagicMock", "AsyncMock", "NonCallableMock", "Mock | AsyncMock"])
def test_should_accept_any_kind_of_mock(run: Run, kind: str) -> None:
    test = f"from unittest.mock import *\ndef test_it(service: Service, port: {kind}): assert service.port is port"
    run(test, app=APP).assert_outcomes(passed=1)


def test_should_only_accept_the_calls_of_the_replaced_class(run: Run) -> None:
    result = run(
        """
from unittest.mock import AsyncMock, Mock
def test_it(service: Service, port: Mock):
    assert isinstance(port, Port)
    assert isinstance(port.wait, AsyncMock)
    assert not callable(port)
    with pytest.raises(AttributeError): port.missing
    with pytest.raises(TypeError): port.call()
""",
        app=APP,
    )

    result.assert_outcomes(passed=1)


@pytest.mark.parametrize("arguments", ["port: Mock, outer: Outer", "outer: Outer, port: Mock"])
def test_should_replace_the_type_in_the_whole_graph(run: Run, arguments: str) -> None:
    test = f"from unittest.mock import Mock\ndef test_it({arguments}): assert outer.service.port is outer.other is port"
    run(test, app=APP, fakes=TWO_FAKES).assert_outcomes(passed=1)


def test_should_find_the_name_in_a_graph_that_shares_objects(run: Run) -> None:
    app = f"""{APP}
class Left:
    def __init__(self, service: Service): self.service = service
class Right:
    def __init__(self, service: Service, retries: int = 3): self.service = service
class Top:
    def __init__(self, left: Left, right: Right): self.left, self.right = left, right
"""
    test = "from unittest.mock import Mock\ndef test_it(top: Top, port: Mock): assert top.left.service.port is port"
    run(test, app=app).assert_outcomes(passed=1)


def test_should_give_the_mock_of_a_fixture_to_the_code(run: Run) -> None:
    test = """
from unittest.mock import Mock
@pytest.fixture
def port(): return Mock(name="mine")
def test_it(service: Service, port: Mock): assert service.port is port and "mine" in repr(port)
"""
    run(test, app=APP).assert_outcomes(passed=1)


def test_should_give_the_mock_prepared_by_a_fixture(run: Run) -> None:
    test = """
from unittest.mock import Mock
@pytest.fixture(autouse=True)
def prepared(port: Mock): port.call.return_value = 3
def test_it(service: Service): assert service.port.call(1) == 3
"""
    run(test, app=APP).assert_outcomes(passed=1)


def test_should_imitate_the_type_that_a_fixture_gives_to_the_name(run: Run) -> None:
    test = """
from unittest.mock import Mock
@pytest.fixture
def service(port: Port): return Service(port)
def test_it(service, port: Mock): assert service.port is port and isinstance(port, Port)
"""
    run(test, app=APP).assert_outcomes(passed=1)


def test_should_give_the_type_found_in_a_fixture_to_the_other_objects(run: Run) -> None:
    test = """
from unittest.mock import Mock
class Gate:
    def __init__(self, way: Port): self.way = way
@pytest.fixture
def service(port: Port): return Service(port)
def test_it(service, gate: Gate, port: Mock): assert gate.way is port
"""
    run(test, app=APP).assert_outcomes(passed=1)


def test_should_not_get_lost_in_a_circular_graph(run: Run) -> None:
    app = (
        f"{APP}\nclass Egg:\n    def __init__(self, hen: 'Hen'): ...\nclass Hen:\n    def __init__(self, egg: Egg): ..."
    )
    result = run("from unittest.mock import Mock\ndef test_it(hen: Hen, port: Mock): ...", app=app)

    result.stdout.fnmatch_lines(["*Circular dependency: Hen -> Egg -> Hen*"])


def test_should_give_the_mock_of_a_fixture_to_wire(run: Run) -> None:
    test = """
from unittest.mock import Mock
@pytest.fixture
def port(): return Mock()
def test_it(wire, port: Mock): assert wire(Service).port is port
"""
    run(test, app=APP, fakes=TWO_FAKES).assert_outcomes(passed=1)


@pytest.fixture
def held() -> Mock:
    return Mock()


def test_should_follow_the_type_of_a_generic_class_given_to_wire(wire: Wire, held: Mock) -> None:
    assert wire(Holder[Clock]).held is held


def test_should_leave_the_arguments_of_patch_alone(run: Run) -> None:
    test = """
from unittest.mock import Mock, patch
class FakePort(Port):
    def call(self, size): return 0
    async def wait(self): ...
@patch("app.Outer")
def test_it(port: Mock, service: Service): assert type(service.port) is FakePort
"""
    run(test, app=APP).assert_outcomes(passed=1)


def test_should_tell_when_nothing_has_the_name_of_the_mock(run: Run) -> None:
    result = run("from unittest.mock import Mock\ndef test_it(service: Service, prot: Mock): ...", app=APP)

    result.assert_outcomes(errors=1)
    result.stdout.fnmatch_lines(
        ["*Nothing that the test asks for has a parameter named `prot` with a class as its type*"]
    )


def test_should_tell_when_the_name_of_the_mock_has_several_types(run: Run) -> None:
    app = f"{APP}\nclass Queue(Port): ...\nclass Worker:\n    def __init__(self, port: Queue): ..."
    test = "from unittest.mock import Mock\ndef test_it(service: Service, worker: Worker, port: Mock): ..."
    result = run(test, app=app)

    result.assert_outcomes(errors=1)
    result.stdout.fnmatch_lines(["*`port: Mock` could replace Port or Queue*"])
