"""Checks that the commits that reach `main` follow Conventional Commits. Other branches are free.

check_commit_messages.py commit FILE    the message being written, if the current branch is `main`
check_commit_messages.py push           the commits that pre-commit is about to push to `main`
check_commit_messages.py title TITLE    the title of a pull request, which becomes the commit
"""

import os
import subprocess
import sys
from pathlib import Path

from conventional_pre_commit.format import ConventionalCommit

ADVICE = """These messages do not follow Conventional Commits, which decide the releases:
{messages}
Write `type: what changes`, with one of these types: {types}."""


def main(arguments: list[str]) -> int:
    rejected = [message for message in _messages_to_check(*arguments) if not _is_accepted(message)]
    if rejected:
        titles = "\n".join(f"  {message.splitlines()[0]}" for message in rejected)
        print(ADVICE.format(messages=titles, types=", ".join(ConventionalCommit.DEFAULT_TYPES)), file=sys.stderr)
    return 1 if rejected else 0


def _messages_to_check(moment: str, text: str = "") -> list[str]:
    if moment == "title":
        return [text]
    if moment == "commit":
        return [Path(text).read_text(encoding="utf-8")] if _git("branch", "--show-current") == "main" else []
    return _pushed_messages() if os.environ["PRE_COMMIT_REMOTE_BRANCH"] == "refs/heads/main" else []


def _pushed_messages() -> list[str]:
    pushed = f"{os.environ['PRE_COMMIT_FROM_REF']}..{os.environ['PRE_COMMIT_TO_REF']}"
    return [message.strip() for message in _git("log", "--format=%B%x00", pushed).split("\0") if message.strip()]


def _is_accepted(message: str) -> bool:
    commit = ConventionalCommit(message)
    return commit.is_merge() or (commit.is_valid() and not commit.has_autosquash_prefix())


def _git(*arguments: str) -> str:
    return subprocess.run(["git", *arguments], check=True, capture_output=True, text=True).stdout.strip()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
