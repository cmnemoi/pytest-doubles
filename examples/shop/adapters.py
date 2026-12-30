from datetime import datetime

from shop.ports import Clock, Mailer


class SystemClock(Clock):
    def now(self) -> datetime:
        return datetime.now()


class SmtpMailer(Mailer):
    def send(self, to: str) -> None:
        raise AssertionError("a test must never send a real mail")
