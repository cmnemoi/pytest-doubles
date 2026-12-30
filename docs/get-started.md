# Get started

You will test a small shop where customers can cancel an order. Create an empty project:

```console
uv init --bare shop && cd shop
uv add --dev pytest-doubles
```

## 1. The application

To cancel an order, the shop talks to a database, a payment provider, a carrier and a mail server. It also needs today's date. An abstract class stands for each of them:

```python title="shop/ports.py"
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date


@dataclass
class Order:
    number: str
    customer: str
    paid: int
    placed_on: date
    is_cancelled: bool = False


class Orders(ABC):
    @abstractmethod
    def get(self, number: str) -> Order: ...

    @abstractmethod
    def save(self, order: Order) -> None: ...


class Payments(ABC):
    @abstractmethod
    def refund(self, order: Order, amount: int) -> None: ...


class Carrier(ABC):
    @abstractmethod
    def stop_delivery(self, order: Order) -> None: ...


class Mailer(ABC):
    @abstractmethod
    def send(self, to: str, subject: str) -> None: ...


class Clock(ABC):
    @abstractmethod
    def today(self) -> date: ...
```

The business rules receive them in their constructors:

```python title="shop/cancel_order.py"
from datetime import timedelta

from shop.ports import Carrier, Clock, Mailer, Order, Orders, Payments


class AlreadyCancelled(Exception): ...


class RefundPolicy:
    """The whole price for 14 days, then half of it."""

    def __init__(self, clock: Clock):
        self.clock = clock

    def amount_for(self, order: Order) -> int:
        is_recent = self.clock.today() - order.placed_on <= timedelta(days=14)
        return order.paid if is_recent else order.paid // 2


class CancelOrder:
    def __init__(
        self,
        orders: Orders,
        payments: Payments,
        carrier: Carrier,
        mailer: Mailer,
        refund_policy: RefundPolicy,
    ):
        self.orders = orders
        self.payments = payments
        self.carrier = carrier
        self.mailer = mailer
        self.refund_policy = refund_policy

    def execute(self, number: str) -> None:
        order = self.orders.get(number)
        if order.is_cancelled:
            raise AlreadyCancelled(number)
        self.payments.refund(order, self.refund_policy.amount_for(order))
        self.carrier.stop_delivery(order)
        self.mailer.send(order.customer, f"Order {number} is cancelled")
        order.is_cancelled = True
        self.orders.save(order)
```

These files do not import `pytest_doubles`, and never will.

## 2. A first test, with one test double

An order can only be cancelled once. This rule only needs the orders, so write an in-memory version of them, in any file of your `tests` folder:

```python title="tests/in_memory_orders.py"
from shop.ports import Order, Orders


class InMemoryOrders(Orders):
    def __init__(self) -> None:
        self.by_number: dict[str, Order] = {}

    def get(self, number: str) -> Order:
        return self.by_number[number]

    def save(self, order: Order) -> None:
        self.by_number[order.number] = order
```

You have nothing to register: the plugin finds `InMemoryOrders` because it inherits from `Orders`. Ask for what the test needs, by type:

```python title="tests/test_cancel_twice.py"
from datetime import date

import pytest

from shop.cancel_order import AlreadyCancelled, CancelOrder
from shop.ports import Order
from tests.in_memory_orders import InMemoryOrders


def test_cancels_an_order_once(cancel_order: CancelOrder, orders: InMemoryOrders):
    orders.save(Order("A-42", "ada", 90, date(2024, 1, 1), is_cancelled=True))

    with pytest.raises(AlreadyCancelled):
        cancel_order.execute("A-42")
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

`CancelOrder` takes five objects, and you wrote one. The plugin built the real `RefundPolicy`, and passed dummies for the payments, the carrier, the mail server and the clock. A dummy refuses to be used, so this test also proves that nobody was refunded twice.

## 3. A test that needs more

Now check the refund itself:

```python title="tests/test_cancel_order.py"
from datetime import date

from shop.cancel_order import CancelOrder
from shop.ports import Order
from tests.fakes import FakeClock, FakePayments
from tests.in_memory_orders import InMemoryOrders


def test_refunds_the_whole_price_for_14_days(
    cancel_order: CancelOrder, orders: InMemoryOrders, payments: FakePayments, clock: FakeClock
):
    orders.save(Order("A-42", "ada", paid=90, placed_on=date(2024, 1, 1)))
    clock.date = date(2024, 1, 15)

    cancel_order.execute("A-42")

    assert payments.refunds == {"A-42": 90}
```

It asks for a fake of the payments and of the clock:

```python title="tests/fakes.py"
from datetime import date

from shop.ports import Carrier, Clock, Mailer, Order, Payments


class FakePayments(Payments):
    def __init__(self) -> None:
        self.refunds: dict[str, int] = {}

    def refund(self, order: Order, amount: int) -> None:
        self.refunds[order.number] = amount


class FakeClock(Clock):
    def __init__(self) -> None:
        self.date = date(2024, 1, 1)

    def today(self) -> date:
        return self.date


class FakeCarrier(Carrier):
    def __init__(self) -> None:
        self.stopped: list[str] = []

    def stop_delivery(self, order: Order) -> None:
        self.stopped.append(order.number)


class FakeMailer(Mailer):
    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    def send(self, to: str, subject: str) -> None:
        self.sent.append((to, subject))
```

The test sets the date, and the `RefundPolicy` inside `CancelOrder` reads it: both have the same `FakeClock`. The names `cancel_order`, `orders` and `clock` are yours to choose, because the plugin only looks at the types.

## 4. When a test double is missing

Delete `FakeCarrier` and run the tests again. The first test still passes, and the second one tells you what to write:

```text
Carrier.stop_delivery was used, but Carrier has no test double.
Write a class that inherits from Carrier in your tests, or give one with a fixture.
------------ pytest-doubles wiring ------------
InMemoryOrders: InMemoryOrders
FakePayments: FakePayments
Carrier: DummyCarrier
FakeMailer: FakeMailer
FakeClock: FakeClock
RefundPolicy: RefundPolicy
CancelOrder: CancelOrder
```

The last lines show what the plugin built for this test. Pytest prints them with each failure.

Next: [change a test double for one test](change-a-double.md).
