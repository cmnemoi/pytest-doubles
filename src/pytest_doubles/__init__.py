"""A pytest plugin that builds the object you want to test and passes it the fakes you wrote."""

from pytest_doubles._errors import AmbiguousFake, DoublesError, MissingFake, MissingValue
from pytest_doubles._wiring import Wire

__all__ = ["AmbiguousFake", "DoublesError", "MissingFake", "MissingValue", "Wire"]
