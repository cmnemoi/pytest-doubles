"""Mocks made by `unittest.mock`, for the tests that ask for one."""

import typing
from typing import Any
from unittest.mock import Mock, NonCallableMock, create_autospec

from pytest_doubles._dependency import Dependency

A_MOCK = Dependency(Mock)
"""What `mailer: Mock` asks for, as long as nothing tells which class it replaces."""


def is_mock(annotation: Any) -> bool:
    """`MockType` of pytest-mock is a union of mocks."""
    options = typing.get_args(annotation) or (annotation,)
    return all(isinstance(option, type) and issubclass(option, NonCallableMock) for option in options)


def mock_of(replaced: Dependency) -> Any:
    return create_autospec(replaced.cls, instance=True)
