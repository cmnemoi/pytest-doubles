class DoublesError(Exception):
    """Base class of the errors raised by pytest-doubles."""


class MissingFake(DoublesError):
    """The code under test used a boundary that no fake replaces."""


class AmbiguousFake(DoublesError):
    """Several fakes fit, and nothing tells which one to use."""


class MissingValue(DoublesError):
    """A constructor needs a plain value, such as an `int`, that nothing provides."""
