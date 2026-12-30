# Change a test double for one test

The code under test receives what the test receives. To change what the code uses, change what the test asks for.

These examples use the shop of [Get started](get-started.md).

## Use another fake

Write the variant as a subclass of the usual fake, and ask for it by type:

```python title="tests/test_mail_is_down.py"
import pytest

from shop import SignUp
from tests.fakes import FakeMailer


class BrokenMailer(FakeMailer):
    def send(self, to: str, subject: str) -> None:
        raise ConnectionError


def test_reports_a_broken_mail_server(sign_up: SignUp, mailer: BrokenMailer):
    with pytest.raises(ConnectionError):
        sign_up.execute("ada")
```

## Prepare a fake

Write a fixture with a return type:

```python title="tests/test_prepared.py"
from datetime import datetime

import pytest

from shop import SignUp
from tests.fakes import FakeClock, FakeMailer


@pytest.fixture
def clock() -> FakeClock:
    clock = FakeClock()
    clock.time = datetime(1999, 12, 31)
    return clock


def test_welcomes_the_class_of_1999(sign_up: SignUp, clock: FakeClock, mailer: FakeMailer):
    sign_up.execute("ada")

    assert mailer.sent == [("ada", "Welcome, class of 1999")]
```

The test must ask for `clock`: a fixture that it does not request changes nothing.

## Try several values

```python title="tests/test_years.py"
from datetime import datetime

import pytest

from shop import Clock, SignUp
from tests.fakes import FakeMailer


class FixedClock(Clock):
    def __init__(self, year: int):
        self.year = year

    def now(self) -> datetime:
        return datetime(self.year, 1, 1)


@pytest.mark.parametrize("clock", [FixedClock(2000), FixedClock(2100)])
def test_shows_the_year(sign_up: SignUp, clock: FixedClock, mailer: FakeMailer):
    sign_up.execute("ada")

    assert mailer.sent == [("ada", f"Welcome, class of {clock.year}")]
```

Pytest creates these instances once for the whole run. If your fake keeps state, parametrize its arguments and build it in a fixture.

## Use a mock

Ask for a `Mock` from `unittest.mock`, and give it the name of the constructor parameter it replaces:

```python title="tests/test_with_a_mock.py"
from unittest.mock import Mock

from shop import SignUp


def test_sends_one_mail(sign_up: SignUp, mailer: Mock):
    sign_up.execute("ada")

    mailer.send.assert_called_once()
```

`SignUp` has a parameter `mailer: Mailer`, so the plugin makes a mock of `Mailer`. This mock refuses the methods and arguments that `Mailer` does not have. All the classes of this test that need a `Mailer` receive it.

To prepare the mock, set it up in the test, or write a fixture with the same name that returns your own. A mock accepts these calls and returns another mock when you did not choose a value, so it tells you less than a fake when the code is wrong.

## Use the real implementation

Ask for its class, and the code receives it:

```python title="tests/test_real_time.py"
from datetime import datetime

from shop import Clock, Welcome


class SystemClock(Clock):  # usually imported from your application
    def now(self) -> datetime:
        return datetime.now()


def test_uses_the_current_year(welcome: Welcome, clock: SystemClock):
    assert str(datetime.now().year) in welcome.subject()
```

## Pass a plain value, or call a function

The plugin does not guess an `int`, a `str` or a `Path`. Use the `wire` fixture and pass them yourself:

```python title="tests/test_app.py"
from pytest_doubles import Wire
from shop import SignUp


def create_app(sign_up: SignUp, debug: bool) -> dict[str, object]:
    return {"sign_up": sign_up, "debug": debug}


def test_creates_the_app(wire: Wire, sign_up: SignUp):
    app = wire(create_app, debug=True)

    assert app == {"sign_up": sign_up, "debug": True}
```

`wire` shares its objects with the rest of the test.
