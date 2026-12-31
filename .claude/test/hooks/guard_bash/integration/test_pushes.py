import time
from collections.abc import Callable
from pathlib import Path

import pytest

UNREAD = "have no outcome that two readings of the standard agree on: one.sv."
PUSH = "git push origin main"


@pytest.fixture(name="ready")
def fixture_ready(
    repository: Path, scratch: Path, git: Callable[..., str]
) -> Callable[..., None]:
    def commit(name: str = "src/main.py", design: str = "one.sv") -> None:
        (repository / name).write_text("VALUE = 1\n")
        git(repository, "commit", "--quiet", "--all", "--message", "Change it")
        (scratch / design).write_text("module top; endmodule\n")

    return commit


@pytest.mark.parametrize(
    "command",
    [
        PUSH,
        "git push",
        "A=1 git push",
        "echo $(git push origin main)",
        "git --no-pager push origin main",
        "bash -c 'git push'",
        "git fetch && git push 2>&1 | tail -1",
    ],
)
def test_a_design_that_nobody_read_holds_a_push_that_changes_pysvsim(
    ready: Callable[..., None], reasons: Callable[..., str], command: str
) -> None:
    ready()
    assert UNREAD in reasons(command)


@pytest.mark.parametrize(
    ("name", "design", "command"),
    [
        ("README.md", "one.sv", PUSH),
        ("src/main.py", "one.txt", PUSH),
        ("src/main.py", "one.sv", "git push origin main:other"),
        ("src/main.py", "one.sv", "git status"),
        ("src/main.py", "one.sv", "grep 'a\\|git push' README.md"),
    ],
)
def test_nothing_else_is_held(
    ready: Callable[..., None], reasons: Callable[..., str], name: str, design: str, command: str
) -> None:
    ready(name, design)
    assert reasons(command) == ""


def test_a_design_holds_the_push_of_a_commit_the_same_command_makes(
    repository: Path,
    scratch: Path,
    declare: Callable[..., object],
    reasons: Callable[..., str],
) -> None:
    declare("6.18")
    (repository / "src/main.py").write_text("VALUE = 1\n")
    (scratch / "one.sv").write_text("module top; endmodule\n")
    message = "pysvsim took any name; §6.18 has each declared first, so it reports the rest"
    assert UNREAD in reasons(f"git commit -qam '{message}' && {PUSH}")


def test_a_push_waits_while_github_does_not_answer(
    ready: Callable[..., None],
    reasons: Callable[..., str],
    program: Callable[[str, str], Path],
    scratch: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(time, "sleep", lambda _: None)
    program("gh", "sys.exit('no network')")
    ready()
    (scratch / "one.sv").write_text("// Left open to #70\nmodule top; endmodule\n")
    assert reasons(PUSH).startswith("GitHub did not say what the issues named in the designs hold")
