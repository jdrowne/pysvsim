from collections.abc import Callable
from pathlib import Path

import pytest

import commit_files
import mechanical

MAIN = "src/main.py"


@pytest.fixture(name="staged")
def fixture_staged(repository: Path, git: Callable[..., str]) -> Callable[[], list[str]]:
    def run() -> list[str]:
        git(repository, "add", "--all")
        commit = commit_files.Commit([("HEAD", None)], set(), [], False)
        return mechanical.staged_problems(repository, commit_files.staged(repository, commit))

    return run


@pytest.mark.parametrize(("name", "text", "expected"), [
    (MAIN, "VALUE = 0  # none\n", []),
    (MAIN, "VALUE = 1\n", [f"{MAIN}: the code itself changes"]),
    ("src/pysvsim/__init__.py", "", []),
    ("src/new.py", "A = 1\n", ["src/new.py: the code itself changes"]),
    ("README.md", "Changed.\n", []),
])
def test_what_is_staged_is_held_against_the_commit_before(
    repository: Path, staged: Callable[[], list[str]], name: str, text: str, expected: list[str]
) -> None:
    (repository / name).parent.mkdir(exist_ok=True)
    (repository / name).write_text(text)
    assert staged() == expected


def test_a_source_file_that_holds_code_is_not_deleted_mechanically(
    repository: Path, staged: Callable[[], list[str]]
) -> None:
    (repository / MAIN).unlink()
    assert staged() == [f"{MAIN}: the code itself changes"]


def test_a_file_that_becomes_a_link_is_not_mechanical(
    repository: Path, staged: Callable[[], list[str]]
) -> None:
    (repository / MAIN).unlink()
    (repository / MAIN).symlink_to("spare.py")
    assert staged() == [f"{MAIN}: the commit changes the type of the file"]
