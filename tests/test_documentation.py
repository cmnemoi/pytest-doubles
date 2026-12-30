"""The projects shown in the README and the documentation work as they are written."""

import re
from pathlib import Path

import pytest

from tools.draw_example import address_of, draw

ROOT = Path(__file__).parent.parent
TITLED_BLOCK = re.compile(r'^```\w+ title="(?P<file>[^"]+)"\n(?P<content>.*?)^```$', re.DOTALL | re.MULTILINE)


@pytest.mark.parametrize(
    ("pages", "passing_tests"),
    [
        (["docs/get-started.md"], 2),
        (["docs/get-started.md", "docs/change-a-double.md"], 9),
    ],
)
def test_should_run_the_documented_project(pytester: pytest.Pytester, pages: list[str], passing_tests: int) -> None:
    given_project_written_in(pages, pytester.path)

    result = pytester.runpytest_subprocess("-p", "no:asyncio", "--rootdir=.", "-o", "pythonpath=.")

    result.assert_outcomes(passed=passing_tests)


@pytest.mark.parametrize(("side", "options"), [("-", ["-p", "no:pytest_doubles"]), ("+", [])])
def test_should_run_both_sides_of_the_readme(pytester: pytest.Pytester, side: str, options: list[str]) -> None:
    given_project_written_in(["docs/get-started.md"], pytester.path)
    test = pytester.path / "tests/test_cancel_twice.py"
    imports = "from shop.cancel_order import RefundPolicy\nfrom tests.fakes import *\n"
    imports += test.read_text(encoding="utf-8").partition("def ")[0]
    test.write_text(imports + side_of_the_diff(side), encoding="utf-8")

    result = pytester.runpytest_subprocess("-p", "no:asyncio", "--rootdir=.", "-o", "pythonpath=.", *options, test)

    result.assert_outcomes(passed=1)


def test_should_show_the_same_example_on_the_home_page() -> None:
    home, diff = [(ROOT / f"docs/{name}").read_text(encoding="utf-8") for name in ("index.md", "assets/example.diff")]

    assert diff in home


def test_should_tell_which_double_the_documented_project_lacks(pytester: pytest.Pytester) -> None:
    given_project_written_in(["docs/get-started.md"], pytester.path)
    fakes = pytester.path / "tests/fakes.py"
    fakes.write_text(re.sub(r"class FakeCarrier.*?(?=class FakeMailer)", "", fakes.read_text(), flags=re.DOTALL))

    result = pytester.runpytest_subprocess("-p", "no:asyncio", "--rootdir=.", "-o", "pythonpath=.")

    result.assert_outcomes(passed=1, failed=1)
    guide = (ROOT / "docs/get-started.md").read_text(encoding="utf-8")
    [report] = re.findall(r"^FakePayments: .*?(?=```)", guide, re.DOTALL | re.MULTILINE)
    assert report in result.stdout.str()


def test_should_draw_the_example_as_it_is_written() -> None:
    diff, image = [(ROOT / f"docs/assets/example.{kind}").read_text(encoding="utf-8") for kind in ("diff", "svg")]

    assert draw(diff) == image, "run `mise run docs:example`"


def test_should_give_the_image_a_new_address_when_it_changes() -> None:
    image = (ROOT / "docs/assets/example.svg").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    assert address_of(image) != address_of(image + " ")
    assert address_of(image) in readme, "run `mise run docs:example`"


def side_of_the_diff(side: str) -> str:
    diff = (ROOT / "docs/assets/example.diff").read_text(encoding="utf-8")
    return "\n".join(line[1:] for line in diff.splitlines() if line[:1] in (side, " ", ""))


def given_project_written_in(pages: list[str], folder: Path) -> None:
    for page in pages:
        for block in TITLED_BLOCK.finditer((ROOT / page).read_text(encoding="utf-8")):
            file = folder / block["file"]
            file.parent.mkdir(exist_ok=True)
            file.write_text(block["content"], encoding="utf-8")
