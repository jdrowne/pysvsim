from collections.abc import Callable
from pathlib import Path

import pytest

import push_tips


@pytest.fixture(name="work")
def fixture_work(repository: Path, git: Callable[..., str]) -> Path:
    (repository / "src/spare.py").write_text("SPARE = 2\n")
    git(repository, "commit", "--quiet", "--all", "--message", "Change it")
    git(repository, "branch", "other")
    return repository


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        ("", ["HEAD"]),
        (" origin", ["HEAD"]),
        (" 2>&1", ["HEAD"]),
        (" origin main > log", ["main"]),
        (" origin main", ["main"]),
        (" -u origin main", ["main"]),
        (" -o ci.skip origin main", ["main"]),
        (" origin +main", ["main"]),
        (" origin HEAD", ["HEAD"]),
        (" origin other:main", ["other"]),
        (" origin HEAD~1:refs/heads/main", ["HEAD~1"]),
        (" origin :main", ["HEAD"]),
        (" origin other HEAD:main", ["HEAD"]),
        (" origin \"$(git rev-parse HEAD)\":main", ["HEAD"]),
        (" origin $branch", ["HEAD"]),
        (" origin `git branch --show-current`", ["HEAD"]),
        (" origin \"$(git branch", ["HEAD"]),
        (" origin 'refs/heads/*:refs/heads/*'", ["main"]),
        (" origin :", ["main"]),
        (" --all", ["main"]),
        (" --mirror origin", ["main"]),
        (" origin other", []),
        (" origin main:other", []),
        (" origin --delete other", []),
        (" --tags", []),
        (" origin v1.0", []),
    ],
)
def test_what_a_push_sends_to_main_is_read_from_its_arguments(
    work: Path, arguments: str, expected: list[str]
) -> None:
    assert push_tips.tips(work, arguments) == expected


@pytest.mark.parametrize(
    ("upstream", "expected"), [(None, []), ("origin/main", ["HEAD"]), ("origin/other", [])]
)
def test_a_push_of_another_branch_goes_where_git_is_told_to_send_it(
    work: Path, git: Callable[..., str], upstream: str | None, expected: list[str]
) -> None:
    git(work, "push", "--quiet", "origin", "other")
    git(work, "switch", "--quiet", "other")
    git(work, "config", "push.default", "upstream")
    if upstream:
        git(work, "branch", "--quiet", "--set-upstream-to", upstream)
    assert push_tips.tips(work, "") == expected


def test_head_of_another_branch_is_not_main(work: Path, git: Callable[..., str]) -> None:
    git(work, "switch", "--quiet", "other")
    assert not push_tips.tips(work, " origin HEAD")


def test_what_several_pushes_send_is_told_once(work: Path) -> None:
    sent = push_tips.every_tip(work, [" origin main", " origin other:main", " origin main"])
    assert sent == ["main", "other"]


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("src/new.py", True),
        ("lib/new.sv", True),
        ("test/unit/test_new.py", True),
        ("test/a\nb.py", True),
        ("README.md", False),
        (".claude/test/new.py", False),
    ],
)
def test_a_push_changes_pysvsim_when_a_commit_it_sends_does(
    repository: Path, git: Callable[..., str], name: str, expected: bool
) -> None:
    (repository / name).parent.mkdir(parents=True, exist_ok=True)
    (repository / name).write_text("NEW = 1\n")
    git(repository, "add", "--all")
    git(repository, "commit", "--quiet", "--message", "Add it")
    assert push_tips.changes_pysvsim(repository, ["HEAD"]) is expected


def test_what_is_on_main_already_is_no_change_of_the_push(work: Path) -> None:
    assert not push_tips.changes_pysvsim(work, ["origin/main"])


def test_a_push_of_nothing_changes_nothing(work: Path) -> None:
    assert not push_tips.changes_pysvsim(work, [])
