from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from shop.ports import Clock


class Reminder:
    def __init__(self, clock: Clock):
        self.clock = clock
