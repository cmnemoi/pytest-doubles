from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Generic, TypeVar

from shop.adapters import SystemClock
from shop.ports import Clock, Mailer, Payments, Repository

Item = TypeVar("Item")


@dataclass
class User:
    name: str


@dataclass
class Order:
    number: int


@dataclass
class Stamp:
    clock: Clock

    def year(self) -> int:
        return self.clock.now().year


@dataclass
class SignUp:
    stamp: Stamp
    mailer: Mailer
    payments: Payments

    def execute(self, name: str) -> int:
        self.mailer.send(name)
        return self.stamp.year()

    def upgrade(self) -> bool:
        try:
            self.payments.charge(10)
        except Exception:
            return False
        return True


@dataclass
class Policy:
    retries: int = 3


class Worker:
    """Its default values are the real implementations."""

    def __init__(
        self,
        clock: Clock = SystemClock(),  # noqa: B008
        fallback: Clock | None = None,
        labelled: Annotated[Clock, "label"] = SystemClock(),  # noqa: B008
        policy: Policy = Policy(retries=5),  # noqa: B008
        now: Callable[[], datetime] = datetime.now,
    ):
        self.clocks = [clock, fallback or SystemClock(), labelled]
        self.policy = policy
        self.now = now


@dataclass
class Accounts:
    users: Repository[User]
    orders: Repository[Order]


@dataclass
class Archive(Generic[Item]):
    items: Repository[Item]


@dataclass
class Holder(Generic[Item]):
    held: Item


class Chicken:
    def __init__(self, egg: "Egg"): ...


class Egg:
    def __init__(self, chicken: Chicken): ...


def create_app(sign_up: SignUp, debug: bool) -> dict[str, object]:
    return {"sign_up": sign_up, "debug": debug}
