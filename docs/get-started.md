# Get started

You will test a small shop that welcomes its new users by mail. Create an empty project:

```console
uv init --bare shop && cd shop
uv add --dev pytest-doubles
```

## 1. The application

`SignUp` needs a mail server and the current time. Two abstract classes stand for them, and `SignUp` receives them in its constructor.

```python title="shop.py"
from abc import ABC, abstractmethod
from datetime import datetime


class Clock(ABC):
    @abstractmethod
    def now(self) -> datetime: ...


class Mailer(ABC):
    @abstractmethod
    def send(self, to: str, subject: str) -> None: ...


class Welcome:
    def __init__(self, clock: Clock):
        self.clock = clock

    def subject(self) -> str:
        return f"Welcome, class of {self.clock.now().year}"


class SignUp:
    def __init__(self, welcome: Welcome, mailer: Mailer):
        self.welcome = welcome
        self.mailer = mailer

    def execute(self, name: str) -> None:
        self.mailer.send(name, self.welcome.subject())
```

The file does not import `pytest_doubles`, and never will.

## 2. The fakes

Write one class per boundary, in any file of your `tests` folder.

```python title="tests/fakes.py"
from datetime import datetime, timedelta

from shop import Clock, Mailer


class FakeClock(Clock):
    def __init__(self) -> None:
        self.time = datetime(2024, 1, 1)

    def now(self) -> datetime:
        return self.time

    def advance(self, days: int) -> None:
        self.time += timedelta(days=days)


class FakeMailer(Mailer):
    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    def send(self, to: str, subject: str) -> None:
        self.sent.append((to, subject))
```

You have nothing to register: each fake inherits from the class it replaces, and the plugin looks for that.

## 3. The test

```python title="tests/test_sign_up.py"
from shop import SignUp
from tests.fakes import FakeClock, FakeMailer


def test_welcomes_a_new_user(sign_up: SignUp, clock: FakeClock, mailer: FakeMailer):
    clock.advance(days=366)

    sign_up.execute("ada")

    assert mailer.sent == [("ada", "Welcome, class of 2025")]
```

Tell pytest where the code and the tests are, then run it:

```toml title="pyproject.toml"
[tool.pytest]
pythonpath = ["."]
testpaths = ["tests"]
```

```console
$ uv run pytest -q
.                                                    [100%]
1 passed
```

`SignUp` and `Welcome` are the real classes. `Welcome` received the `FakeClock` that the test moves forward. The names `sign_up`, `clock` and `mailer` are yours to choose: only the types count.

## 4. Remove a fake

Delete `FakeMailer` and its import, remove `mailer` from the test, and run it again:

```text
Mailer.send was used, but Mailer has no test double.
Write a class that inherits from Mailer in your tests, or give one with a fixture.
------------ pytest-doubles wiring ------------
FakeClock: FakeClock
Welcome: Welcome
Mailer: DummyMailer
SignUp: SignUp
```

The last lines show what the plugin built for this test. Pytest prints them with each failure.

Next: [change a test double for one test](change-a-double.md).
