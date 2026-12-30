"""Draws the example of the README: `docs/assets/example.diff` becomes `docs/assets/example.svg`."""

import re
from hashlib import sha256
from pathlib import Path
from xml.sax.saxutils import escape

from pygments.lexers import PythonLexer
from pygments.styles import get_style_by_name

ROOT = Path(__file__).parent.parent
ASSETS = ROOT / "docs" / "assets"
README = ROOT / "README.md"
ADDRESS = "https://raw.githubusercontent.com/cmnemoi/pytest-doubles/main/docs/assets/example.svg"
TITLE = "tests/test_cancel_twice.py"

FONT_SIZE = 15
CHARACTER_WIDTH = 9
LINE_HEIGHT = 25
BACKDROP = 28
CODE_LEFT = BACKDROP + 48
CODE_TOP = BACKDROP + 58
RIGHT_MARGIN = 28

STYLE = get_style_by_name("github-dark")
ROW_COLORS = {"-": "#f8514930", "+": "#3fb95030"}
SIGN_COLORS = {"-": "#ff7b72", "+": "#56d364"}
WINDOW_BUTTONS = ["#ff5f56", "#ffbd2e", "#27c93f"]


def address_of(image: str) -> str:
    """Changes with the image, because GitHub, PyPI and browsers keep a copy of each address."""
    return f"{ADDRESS}?v={sha256(image.encode()).hexdigest()[:8]}"


def draw(diff: str) -> str:
    lines = diff.splitlines()
    width = CODE_LEFT + max(map(len, lines)) * CHARACTER_WIDTH + RIGHT_MARGIN + BACKDROP
    height = CODE_TOP + len(lines) * LINE_HEIGHT + 18 + BACKDROP
    return "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}"'
            f' font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="{FONT_SIZE}">',
            *_window(width, height),
            *(element for row, line in enumerate(lines) for element in _row(row, line, width)),
            "</svg>\n",
        ]
    )


def _window(width: int, height: int) -> list[str]:
    window_width, window_height = width - 2 * BACKDROP, height - 2 * BACKDROP
    buttons = [
        f'<circle cx="{BACKDROP + 20 + position * 20}" cy="{BACKDROP + 21}" r="6" fill="{color}"/>'
        for position, color in enumerate(WINDOW_BUTTONS)
    ]
    return [
        '<defs><linearGradient id="backdrop" x2="1" y2="1">'
        '<stop stop-color="#4051b5"/><stop offset="1" stop-color="#7e8fe6"/></linearGradient></defs>',
        f'<rect width="{width}" height="{height}" rx="12" fill="url(#backdrop)"/>',
        f'<rect x="{BACKDROP}" y="{BACKDROP}" width="{window_width}" height="{window_height}" rx="10"'
        f' fill="{STYLE.background_color}"/>',
        *buttons,
        f'<text x="{width // 2}" y="{BACKDROP + 26}" text-anchor="middle" font-size="13" fill="#8b949e">{TITLE}</text>',
    ]


def _row(row: int, line: str, width: int) -> list[str]:
    sign, code = line[:1], line[1:]
    top = CODE_TOP + row * LINE_HEIGHT
    baseline = top + 17
    elements = []
    if sign in ROW_COLORS:
        elements = [
            f'<rect x="{BACKDROP}" y="{top}" width="{width - 2 * BACKDROP}" height="{LINE_HEIGHT}"'
            f' fill="{ROW_COLORS[sign]}"/>',
            f'<text x="{BACKDROP + 20}" y="{baseline}" fill="{SIGN_COLORS[sign]}">{sign}</text>',
        ]
    return elements + _highlighted(code, baseline)


def _highlighted(code: str, baseline: int) -> list[str]:
    """One element per word, placed by its column: the alignment does not depend on the reader's font."""
    elements, column = [], 0
    for token_type, text in PythonLexer(stripnl=False, ensurenl=False).get_tokens(code):
        if text.strip():
            color = STYLE.style_for_token(token_type)["color"] or "e6edf3"
            left = CODE_LEFT + column * CHARACTER_WIDTH
            elements.append(
                f'<text x="{left}" y="{baseline}" textLength="{len(text) * CHARACTER_WIDTH}" fill="#{color}">'
                f"{escape(text)}</text>"
            )
        column += len(text)
    return elements


if __name__ == "__main__":
    example = (ASSETS / "example.diff").read_text(encoding="utf-8")
    image = draw(example)
    (ASSETS / "example.svg").write_text(image, encoding="utf-8")
    readme = README.read_text(encoding="utf-8")
    README.write_text(re.sub(re.escape(ADDRESS) + r"[^)]*", address_of(image), readme), encoding="utf-8")
