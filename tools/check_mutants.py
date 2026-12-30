"""Checks what `mutmut run` found: a test notices each change, or `tests/accepted_mutants.toml` says why none can.

`# pragma: no mutate` would hide every change of a line, even those that a test should notice.
"""

import subprocess
import sys
import tomllib
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

ACCEPTED_MUTANTS = Path("tests/accepted_mutants.toml")
UNNOTICED = {"survived", "no tests"}
UNFINISHED = {"not checked", "check was interrupted by user"}


@dataclass(frozen=True)
class Mutant:
    name: str
    before: str
    after: str


@dataclass(frozen=True)
class Accepted:
    """Pieces of code that may replace another one, because the behaviour stays the same."""

    code: str
    becomes: tuple[str, ...]
    reason: str
    place: str = ""

    def explains(self, mutant: Mutant, replacement: str) -> bool:
        before, after = _on_one_line(mutant.before), _on_one_line(mutant.after)
        return mutant.name.startswith(self.place) and any(
            _on_one_line(before[:start] + replacement + before[start + len(self.code) :]) == after
            for start in _positions_of(self.code, before)
        )


def main() -> int:
    statuses = _statuses()
    if not statuses or UNFINISHED & set(statuses.values()):
        print("The mutation tests did not finish.", file=sys.stderr)
        return 1
    names = [name for name, status in statuses.items() if status in UNNOTICED]
    with ThreadPoolExecutor() as executor:
        unnoticed = list(executor.map(_read_mutant, names))
    complaints = complaints_about(unnoticed, _read_accepted_mutants())
    print("\n".join([*complaints, f"{len(statuses)} changes, {len(unnoticed)} that no test notices."]))
    return 1 if complaints else 0


def complaints_about(unnoticed: list[Mutant], accepted: list[Accepted]) -> list[str]:
    entries = [(entry, replacement) for entry in accepted for replacement in entry.becomes]
    explained = {
        (mutant, entry, replacement)
        for mutant in unnoticed
        for entry, replacement in entries
        if entry.explains(mutant, replacement)
    }
    holes = set(unnoticed) - {mutant for mutant, _, _ in explained}
    useful = {(entry, replacement) for _, entry, replacement in explained}
    return [
        *(
            f"No test notices this change:\n  {mutant.name}\n  - {mutant.before}\n  + {mutant.after}\n"
            f"Write a test that does, or explain it in {ACCEPTED_MUTANTS}.\n"
            for mutant in unnoticed
            if mutant in holes
        ),
        *(
            f"{ACCEPTED_MUTANTS} no longer needs `{entry.code}` -> `{replacement}`. Remove it.\n"
            for entry, replacement in entries
            if (entry, replacement) not in useful
        ),
    ]


def _statuses() -> dict[str, str]:
    lines = [line.strip() for line in _mutmut("results", "--all", "true").splitlines() if ": " in line]
    return dict(line.split(": ", 1) for line in lines)


def _read_mutant(name: str) -> Mutant:
    lines = _mutmut("show", name).splitlines()
    before, after = (
        " ".join(line[1:].strip() for line in lines if line.startswith(sign) and not line.startswith(sign * 3))
        for sign in "-+"
    )
    return Mutant(_readable(name), before, after)


def _readable(name: str) -> str:
    """`app.xǁPortǁcall__mutmut_1` is `app.Port.call`, and `app.x_run__mutmut_1` is `app.run`."""
    function, _, _ = name.partition("__mutmut_")
    return function.replace(".xǁ", ".").replace("ǁ", ".").replace(".x_", ".")


def _read_accepted_mutants() -> list[Accepted]:
    entries = tomllib.loads(ACCEPTED_MUTANTS.read_text(encoding="utf-8"))["accepted"]
    return [Accepted(**{**entry, "becomes": tuple(entry["becomes"])}) for entry in entries]


def _mutmut(*arguments: str) -> str:
    return subprocess.run(["mutmut", *arguments], check=True, capture_output=True, text=True).stdout


def _on_one_line(code: str) -> str:
    return " ".join(code.split())


def _positions_of(piece: str, code: str) -> Iterator[int]:
    start = code.find(piece)
    while start != -1:
        yield start
        start = code.find(piece, start + 1)


if __name__ == "__main__":
    sys.exit(main())
