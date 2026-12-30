"""The commits that reach `main` follow Conventional Commits, because they decide the releases."""

import subprocess
from pathlib import Path

import pytest

from tools.check_commit_messages import main


@pytest.fixture
def repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    for variable in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE"):
        monkeypatch.delenv(variable, raising=False)
    git("init", "--quiet", "--initial-branch=main")
    git("config", "user.name", "ada")
    git("config", "user.email", "ada@example.com")
    commit("feat: start")
    return tmp_path


def git(*arguments: str) -> str:
    return subprocess.run(["git", *arguments], check=True, capture_output=True, text=True).stdout.strip()


def commit(message: str) -> str:
    git("commit", "--quiet", "--allow-empty", "--no-verify", "-m", message)
    return git("rev-parse", "HEAD")


@pytest.mark.parametrize(
    ("message", "is_accepted"),
    [
        ("feat: add a hook", True),
        ("fix(plugin)!: rename the fixture\n\nIt had a bad name.", True),
        ("Merge branch 'hooks'", True),
        ("add a hook", False),
        ("feature: add a hook", False),
        ("fixup! feat: add a hook", False),
    ],
)
def test_should_check_a_commit_on_main(repository: Path, message: str, is_accepted: bool) -> None:
    file = repository / "message"
    file.write_text(message, encoding="utf-8")

    assert main(["commit", str(file)]) == (0 if is_accepted else 1)


def test_should_leave_other_branches_alone(repository: Path) -> None:
    git("switch", "--quiet", "--create", "try-something")
    file = repository / "message"
    file.write_text("wip", encoding="utf-8")

    assert main(["commit", str(file)]) == 0


@pytest.mark.parametrize(("branch", "status"), [("refs/heads/main", 1), ("refs/heads/try-something", 0)])
def test_should_check_every_commit_pushed_to_main(
    repository: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], branch: str, status: int
) -> None:
    given_push(monkeypatch, branch, since=git("rev-parse", "HEAD"))
    commit("wip")
    commit("fix: finish")

    assert main(["push"]) == status
    assert ("wip" in capsys.readouterr().err) == bool(status)


def test_should_accept_a_push_of_valid_commits(repository: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    given_push(monkeypatch, "refs/heads/main", since=git("rev-parse", "HEAD"))
    commit("fix: finish")

    assert main(["push"]) == 0


@pytest.mark.parametrize(("title", "status"), [("docs: explain the hooks", 0), ("Explain the hooks", 1)])
def test_should_check_the_title_of_a_pull_request(title: str, status: int) -> None:
    assert main(["title", title]) == status


def given_push(monkeypatch: pytest.MonkeyPatch, branch: str, since: str) -> None:
    monkeypatch.setenv("PRE_COMMIT_REMOTE_BRANCH", branch)
    monkeypatch.setenv("PRE_COMMIT_FROM_REF", since)
    monkeypatch.setenv("PRE_COMMIT_TO_REF", "HEAD")
