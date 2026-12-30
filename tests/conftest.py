from typing import Protocol

import pytest

APP = """
from abc import ABC, abstractmethod
from email.policy import Policy

class Port(ABC):
    level: int
    @property
    @abstractmethod
    def size(self): ...
    @abstractmethod
    def call(self): ...
    @abstractmethod
    def __enter__(self): ...

class Service:
    def __init__(self, port: Port, now=print): self.port = port
    def run(self):
        try: self.port.call()
        except Exception: return "hidden"

class Sealed(ABC):
    def __init_subclass__(cls): raise TypeError("sealed")
    @abstractmethod
    def call(self): ...
"""


class Run(Protocol):
    def __call__(self, test: str, app: str = ..., **files: str) -> pytest.RunResult: ...


@pytest.fixture
def run(pytester: pytest.Pytester) -> Run:
    pytester.makeini("[pytest]\ntestpaths = checks\npythonpath = .")
    # Not "tests": this package is already loaded, and the project under test runs in the same process.
    checks = pytester.mkpydir("checks")

    def run(test: str, app: str = APP, **files: str) -> pytest.RunResult:
        pytester.makepyfile(app=app)
        for name, content in {"test_it": test, **files}.items():
            path = name if "/" in name else name.replace("__", "/")
            file = checks / f"{path}.py"
            file.parent.mkdir(exist_ok=True)
            file.parent.joinpath("__init__.py").touch()
            file.write_text(f"import pytest\nfrom app import *\n{content}")
        return pytester.runpytest_inprocess("-p", "no:asyncio")

    return run
