class DoublesError(Exception):
    """Base class of the errors raised by pytest-doubles."""


class MissingDouble(DoublesError):
    """The code under test used a boundary that no double replaces."""


class AmbiguousDouble(DoublesError):
    """Several doubles fit, and nothing tells which one to use."""


class MissingValue(DoublesError):
    """A constructor needs a plain value, such as an `int`, that nothing provides."""
