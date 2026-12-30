"""Each change that no test notices is either a hole in the tests, or accepted with a reason."""

import pytest

from tools.check_mutants import Accepted, Mutant, complaints_about

STRICT = Mutant("app.pair", before="zip(names,  ages, strict=False)", after="zip(names, ages, strict=None)")
NOT_STRICT = Mutant("app.pair", before="zip(names, ages, strict=False)", after="zip(names, ages, )")
SAME_STRICT = Accepted(code="strict=False", becomes=("strict=None", ""), reason="None means False.")


def test_should_accept_the_listed_changes() -> None:
    assert complaints_about([STRICT, NOT_STRICT], [SAME_STRICT]) == []


def test_should_complain_about_a_change_that_is_not_listed() -> None:
    mutant = Mutant("app.pair", before="zip(names, ages, strict=False)", after="zip(None, ages, strict=False)")

    [complaint] = complaints_about([STRICT, NOT_STRICT, mutant], [SAME_STRICT])

    assert "app.pair" in complaint
    assert "zip(None, ages, strict=False)" in complaint


def test_should_find_the_change_anywhere_in_the_line() -> None:
    mutant = Mutant("app.pair", before="left(strict=False), right(strict=False)", after="left(strict=False), right()")
    accepted = Accepted(code="strict=False", becomes=("",), reason="It is the default.")

    assert complaints_about([mutant], [accepted]) == []


def test_should_complain_about_an_entry_that_is_no_longer_needed() -> None:
    [complaint] = complaints_about([STRICT], [SAME_STRICT])

    assert "`strict=False` -> ``" in complaint


@pytest.mark.parametrize(("place", "complaints"), [("app.pair", 0), ("app", 0), ("app.other", 2)])
def test_should_only_accept_the_change_in_its_place(place: str, complaints: int) -> None:
    accepted = Accepted(code="strict=False", becomes=("strict=None",), reason="None means False.", place=place)

    assert len(complaints_about([STRICT], [accepted])) == complaints
