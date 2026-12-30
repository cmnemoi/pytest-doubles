"""A pytest plugin that builds the object you want to test and passes it your test doubles."""

from pytest_doubles._errors import AmbiguousDouble, DoublesError, MissingDouble, MissingValue
from pytest_doubles._wiring import Wire

__all__ = ["AmbiguousDouble", "DoublesError", "MissingDouble", "MissingValue", "Wire"]
