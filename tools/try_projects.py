"""Tries pytest-doubles on the open source projects of `tools/projects.toml`.

For each project:

1. Run its own tests with and without the plugin. It must change nothing, and take little time.
2. Ask the plugin for each class of the project. It must build it, or say why it cannot.

This runs the code of these projects: prefer the GitHub workflow, or a machine that you can throw away.
"""

import json
import os
import subprocess
import sys
import time
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).parents[1]
FOLDER = ROOT / ".cache" / "projects"
PYTHON = "3.14"
WITHOUT_PLUGIN = ("-p", "no:pytest_doubles")
ROUNDS = 2
HEADER = """| Project | Lines | Tests | Changed by the plugin | Time | Built | Refused | Failed | Crashed |
|---|--:|--:|--:|--:|--:|--:|--:|--:|"""


@dataclass(frozen=True)
class Project:
    name: str
    use: str
    repository: str
    commit: str
    install: list[str]
    package: str
    tests: list[str] = field(default_factory=list)
    setup: str = ""
    options_to_build: list[str] = field(default_factory=list)
    tag: str = ""

    @property
    def source(self) -> Path:
        return FOLDER / self.name / "source"

    @property
    def environment(self) -> Path:
        return FOLDER / self.name / "environment"


@dataclass(frozen=True)
class Comparison:
    """The tests of a project, without the plugin then with it."""

    without: dict[str, str]
    with_plugin: dict[str, str]
    seconds_without: float
    seconds_with: float

    @property
    def changed(self) -> list[str]:
        names = {**self.without, **self.with_plugin}
        return [
            f"{name}: {self.without.get(name, 'absent')} -> {self.with_plugin.get(name, 'absent')}"
            for name in names
            if self.without.get(name) != self.with_plugin.get(name)
        ]

    @property
    def problems(self) -> list[str]:
        nothing_ran = [] if "passed" in self.without.values() else ["No test passes, even without the plugin."]
        return [*nothing_ran, *self.changed]


def main(names: list[str]) -> int:
    settings = tomllib.loads((ROOT / "tools" / "projects.toml").read_text(encoding="utf-8"))
    packages_before = settings.pop("packages_before")
    if names == ["--list"]:
        print(json.dumps(list(settings)))
        return 0
    problems = []
    lines = [HEADER]
    for name in names or settings:
        project = Project(name=name, **settings[name])
        print(f"{name}: {project.use}", file=sys.stderr)
        _prepare(project, packages_before)
        comparison = _compare(project) if project.tests else None
        outcomes, crashes = _build_every_class(project)
        lines.append(_line_about(project, comparison, outcomes))
        nothing_built = [] if outcomes.get("built") else ["The plugin builds no class."]
        found = [*(comparison.problems if comparison else []), *nothing_built, *crashes]
        problems += [f"{name}: {problem}" for problem in found]
    print("\n".join([*lines, "", *problems]))
    return 1 if problems else 0


def _prepare(project: Project, packages_before: str) -> None:
    if not project.source.exists():
        project.source.mkdir(parents=True)
        _run(project, "git", "init", "--quiet")
        _run(project, "git", "fetch", "--quiet", "--depth", "1", project.repository, project.commit)
        _run(project, "git", "checkout", "--quiet", "FETCH_HEAD")
        if project.tag:
            _run(project, "git", "tag", "--no-sign", project.tag)
        _run(project, "uv", "venv", "--quiet", "--python", PYTHON, str(project.environment))
        install = ["uv", "pip", "install", "--quiet", "--exclude-newer", packages_before, "pytest>=9.1"]
        _run(project, *install, *project.install)
    _run(project, "uv", "pip", "install", "--quiet", "--no-deps", "--editable", str(ROOT))


def _run(project: Project, *command: str) -> None:
    subprocess.run(command, check=True, cwd=project.source, env={**os.environ, "VIRTUAL_ENV": str(project.environment)})


def _compare(project: Project) -> Comparison:
    """The first round also fills the caches of the disk: keep the fastest one."""
    without, with_plugin = [], []
    for _ in range(ROUNDS):
        without.append(_run_tests(project, *WITHOUT_PLUGIN))
        with_plugin.append(_run_tests(project))
    return Comparison(
        without=without[0][0],
        with_plugin=with_plugin[0][0],
        seconds_without=min(seconds for _, seconds in without),
        seconds_with=min(seconds for _, seconds in with_plugin),
    )


def _run_tests(project: Project, *options: str) -> tuple[dict[str, str], float]:
    report = FOLDER / project.name / "tests.xml"
    report.unlink(missing_ok=True)
    start = time.perf_counter()
    _pytest(project, f"--junitxml={report}", *options, *project.tests)
    return read_statuses(report), time.perf_counter() - start


def read_statuses(report: Path) -> dict[str, str]:
    """The status of each test in a JUnit report."""
    cases = ElementTree.parse(report).iter("testcase")
    return {
        f"{case.get('classname')}::{case.get('name')}": next(
            (child.tag for child in case if child.tag in ("error", "failure", "skipped")), "passed"
        )
        for case in cases
    }


def _build_every_class(project: Project) -> tuple[dict[str, int], list[str]]:
    generated = FOLDER / project.name / "test_every_class.py"
    generated.write_text("import build_every_class\nbuild_every_class.write_tests(globals())\n", encoding="utf-8")
    report = FOLDER / project.name / "classes.json"
    report.unlink(missing_ok=True)
    # Without the options of the project, which may refuse a file from another folder.
    options = ["-c", os.devnull, f"--rootdir={project.source}", "-W", "ignore", "-p", "build_every_class", "--tb=no"]
    _pytest(
        project,
        *options,
        *project.options_to_build,
        str(generated),
        PYTHONPATH=str(ROOT / "tools"),
        PROJECT_PACKAGE=project.package,
        PROJECT_SETUP=project.setup,
        PROJECT_REPORT=str(report),
    )
    found = json.loads(report.read_text(encoding="utf-8"))
    return found["outcomes"], found["crashes"]


def _pytest(project: Project, *options: str, **variables: str) -> None:
    """The tests may fail: some of them need a network or a server. Only a difference is a problem."""
    log = FOLDER / project.name / "pytest.log"
    with log.open("w", encoding="utf-8") as output:
        subprocess.run(
            [project.environment / "bin" / "python", "-m", "pytest", "-q", "-p", "no:cacheprovider", *options],
            check=False,
            cwd=project.source,
            env={**os.environ, **variables},
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
        )


def _line_about(project: Project, comparison: Comparison | None, outcomes: dict[str, int]) -> str:
    tests = ["-", "-", "-"]
    if comparison:
        seconds = f"{comparison.seconds_without:.1f} s -> {comparison.seconds_with:.1f} s"
        tests = [str(len(comparison.without)), str(len(comparison.changed)), seconds]
    classes = [str(outcomes.get(outcome, 0)) for outcome in ("built", "refused", "failed", "crashed")]
    return f"| {' | '.join([project.name, f'{_count_lines(project):,}', *tests, *classes])} |"


def _count_lines(project: Project) -> int:
    return sum(file.read_bytes().count(b"\n") for file in project.source.rglob("*.py") if file.is_file())


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
