"""Only holds fakes, despite its name."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import TypeVar

from shop.ports import Clock as ClockPort
from shop.ports import Mailer, Repository
from shop.services import User

Item = TypeVar("Item")


class FakeClock(ClockPort):
    def __init__(self) -> None:
        self.time = datetime(2024, 1, 1)

    def now(self) -> datetime:
        return self.time

    def advance(self, days: int) -> None:
        self.time += timedelta(days=days)


@dataclass(slots=True)
class FakeMailer(Mailer):
    clock: ClockPort
    sent: list[tuple[str, int]] = field(default_factory=list)

    def send(self, to: str) -> None:
        self.sent.append((to, self.clock.now().year))


class BrokenMailer(FakeMailer):
    def send(self, to: str) -> None:
        raise ConnectionError


class InMemoryRepository(Repository[Item]):
    def __init__(self) -> None:
        self.items: list[Item] = []

    def add(self, item: Item) -> None:
        self.items.append(item)

    def all(self) -> list[Item]:
        return self.items


class InMemoryUsers(InMemoryRepository[User]): ...
