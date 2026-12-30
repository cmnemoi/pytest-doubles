import sys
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

class NoHeir(type(ABC)):
    def __new__(cls, name, bases, body):
        if any(isinstance(base, NoHeir) for base in bases): raise TypeError("sealed")
        return super().__new__(cls, name, bases, body)
class Sealed(ABC, metaclass=NoHeir):
    @abstractmethod
    def call(self): ...
"""


@pytest.fixture(autouse=True)
def forget_previous_tests() -> None:
    """The plugin remembers what it reads. A test must not pass thanks to what another one made it read."""
    modules = [module for name, module in sys.modules.items() if name.startswith("pytest_doubles.")]
    for function in [value for module in modules for value in vars(module).values()]:
        if hasattr(function, "cache_clear"):
            function.cache_clear()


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
