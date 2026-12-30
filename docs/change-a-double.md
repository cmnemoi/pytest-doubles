# Change a test double for one test

The code under test receives what the test receives. To change what the code uses, change what the test asks for.

These examples use the shop of [Get started](get-started.md).

## Use another fake

Write the variant as a subclass of the usual fake, and ask for it by type:

```python title="tests/test_payments_are_down.py"
from datetime import date

import pytest

from shop.cancel_order import CancelOrder
from shop.ports import Order
from tests.fakes import FakeCarrier, FakePayments
from tests.in_memory_orders import InMemoryOrders


class BrokenPayments(FakePayments):
    def refund(self, order: Order, amount: int) -> None:
        raise ConnectionError


def test_still_delivers_when_the_refund_fails(
    cancel_order: CancelOrder, orders: InMemoryOrders, payments: BrokenPayments, carrier: FakeCarrier
):
    orders.save(Order("A-42", "ada", paid=90, placed_on=date(2024, 1, 1)))

    with pytest.raises(ConnectionError):
        cancel_order.execute("A-42")

    assert carrier.stopped == []
```

## Prepare a double

Write a fixture with a return type:

```python title="tests/test_late_refund.py"
from datetime import date

import pytest

from shop.cancel_order import CancelOrder
from shop.ports import Order
from tests.fakes import FakeClock, FakePayments
from tests.in_memory_orders import InMemoryOrders


@pytest.fixture
def orders() -> InMemoryOrders:
    orders = InMemoryOrders()
    orders.save(Order("A-42", "ada", paid=90, placed_on=date(2024, 1, 1)))
    return orders


def test_refunds_half_of_the_price_after_14_days(
    cancel_order: CancelOrder, orders: InMemoryOrders, payments: FakePayments, clock: FakeClock
):
    clock.date = date(2024, 1, 16)

    cancel_order.execute("A-42")

    assert payments.refunds == {"A-42": 45}
```

The test must ask for `orders`: a fixture that it does not request changes nothing.

## Try several values

```python title="tests/test_refund_policy.py"
from datetime import date

import pytest

from shop.cancel_order import RefundPolicy
from shop.ports import Clock, Order


class FixedClock(Clock):
    def __init__(self, day: int):
        self.day = day

    def today(self) -> date:
        return date(2024, 1, self.day)


@pytest.mark.parametrize(("clock", "refund"), [(FixedClock(15), 90), (FixedClock(16), 45)])
def test_refunds_less_after_14_days(refund_policy: RefundPolicy, clock: FixedClock, refund: int):
    order = Order("A-42", "ada", paid=90, placed_on=date(2024, 1, 1))

    assert refund_policy.amount_for(order) == refund
```

Pytest creates these instances once for the whole run. If your double keeps state, parametrize its arguments and build it in a fixture.

## Use a mock

Ask for a `Mock` from `unittest.mock`, and give it the name of the constructor parameter it replaces:

```python title="tests/test_with_a_mock.py"
from datetime import date
from unittest.mock import Mock

from shop.cancel_order import CancelOrder
from shop.ports import Order
from tests.in_memory_orders import InMemoryOrders


def test_tells_the_customer(cancel_order: CancelOrder, orders: InMemoryOrders, mailer: Mock):
    orders.save(Order("A-42", "ada", paid=90, placed_on=date(2024, 1, 1)))

    cancel_order.execute("A-42")

    mailer.send.assert_called_once_with("ada", "Order A-42 is cancelled")
```

`CancelOrder` has a parameter `mailer: Mailer`, so the plugin makes a mock of `Mailer`. This mock refuses the methods and arguments that `Mailer` does not have. The classes of this test that need a `Mailer` receive it, and the other parameters keep their usual doubles.

To prepare the mock, set it up in the test, or write a fixture with the same name that returns your own.

We recommend fakes. A mock returns another mock when you did not choose a value, so it tells you less when the code is wrong.

## Use the real implementation

Ask for its class, and the code receives it:

```python title="tests/test_real_clock.py"
from datetime import date

from shop.cancel_order import RefundPolicy
from shop.ports import Clock, Order


class SystemClock(Clock):  # usually imported from your application
    def today(self) -> date:
        return date.today()


def test_refunds_an_order_of_today(refund_policy: RefundPolicy, clock: SystemClock):
    order = Order("A-42", "ada", paid=90, placed_on=date.today())

    assert refund_policy.amount_for(order) == 90
```

## Pass a plain value, or call a function

The plugin does not guess an `int`, a `str` or a `Path`. Use the `wire` fixture and pass them yourself:

```python title="tests/test_nightly_job.py"
from datetime import date

from pytest_doubles import Wire
from shop.cancel_order import CancelOrder
from shop.ports import Order
from tests.fakes import FakePayments
from tests.in_memory_orders import InMemoryOrders


class CancelUnpaidOrders:  # usually imported from your application
    def __init__(self, cancel_order: CancelOrder, batch_size: int):
        self.cancel_order = cancel_order
        self.batch_size = batch_size

    def run(self, numbers: list[str]) -> None:
        for number in numbers[: self.batch_size]:
            self.cancel_order.execute(number)


def test_stops_at_the_end_of_the_batch(wire: Wire, orders: InMemoryOrders, payments: FakePayments):
    for number in ("A-1", "A-2", "A-3"):
        orders.save(Order(number, "ada", paid=0, placed_on=date(2024, 1, 1)))
    job = wire(CancelUnpaidOrders, batch_size=2)

    job.run(["A-1", "A-2", "A-3"])

    assert list(payments.refunds) == ["A-1", "A-2"]
```

`wire` shares its objects with the rest of the test.
