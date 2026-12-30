from abc import ABC, abstractmethod
from datetime import datetime
from typing import Generic, Protocol, TypeVar

Item = TypeVar("Item")


class Clock(Protocol):
    def now(self) -> datetime: ...


class Mailer(ABC):
    @abstractmethod
    def send(self, to: str) -> None: ...


class Payments(ABC):
    """Has no fake."""

    CURRENCY = "EUR"
    provider: str

    @property
    @abstractmethod
    def balance(self) -> int: ...

    @abstractmethod
    def charge(self, amount: int) -> None: ...

    @abstractmethod
    def __enter__(self) -> "Payments": ...


class Repository(ABC, Generic[Item]):
    @abstractmethod
    def add(self, item: Item) -> None: ...

    @abstractmethod
    def all(self) -> list[Item]: ...
