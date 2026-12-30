# pytest-doubles

A pytest plugin that builds the object you want to test and passes it your test doubles.

```console
uv add --dev pytest-doubles
```

You need Python 3.11 and pytest 9.1, or newer versions.

## Example

Given an application:

```python title="shop.py"
from abc import ABC, abstractmethod


class Mailer(ABC):
    @abstractmethod
    def send(self, to: str) -> None: ...


class SignUp:
    def __init__(self, mailer: Mailer):
        self.mailer = mailer

    def execute(self, name: str) -> None:
        self.mailer.send(name)
```

and a fake in your tests:

```python title="tests/fakes.py"
from shop import Mailer


class FakeMailer(Mailer):
    def __init__(self) -> None:
        self.sent: list[str] = []

    def send(self, to: str) -> None:
        self.sent.append(to)
```

you ask for both by type:

```python title="tests/test_sign_up.py"
from shop import SignUp
from tests.fakes import FakeMailer


def test_sends_a_mail(sign_up: SignUp, mailer: FakeMailer):
    sign_up.execute("ada")

    assert mailer.sent == ["ada"]
```

The plugin reads the constructor of `SignUp`, sees that it needs a `Mailer`, and finds `FakeMailer` because it inherits from it. The test and `SignUp` share the same instance.

Add a dependency to `SignUp` tomorrow, and this test stays as it is.

## When a test double is missing

You only write the doubles your tests use. A dependency without one receives a dummy, and the test passes as long as the code does not touch it. When the code does, the test fails, even inside a `try`/`except`:

```text
Payments.charge was used, but Payments has no test double.
Write a class that inherits from Payments in your tests, or give one with a fixture.
```

## Where to go

- New here? [Get started](get-started.md) takes you from an empty folder to a passing test.
- One test needs a different setup? [Change a test double for one test](change-a-double.md).
- Surprised by what you received? [How arguments are resolved](resolution.md).
- Wondering whether you need it? [Compared with mocks, fixtures and containers](comparison.md).
