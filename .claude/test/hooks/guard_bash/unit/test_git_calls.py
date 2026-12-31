from pathlib import Path

import pytest

import guard_bash

ROOT = Path("/repository")


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("git -C a --no-pager push origin main", [("", "push origin main")]),
        ("git add a && git commit", [("", "add a"), ("", "commit")]),
        ("git add a 'b", [("", "add a")]),
        ("env -u A git commit", [("", "commit")]),
        ("env --unset A git commit", [("", "commit")]),
        ("env --unset A xargs git add", [("xargs", "add")]),
        ("ls | xargs git add", [("xargs", "add")]),
        ("$G commit -a", [("${G}", "commit -a")]),
        ("$X git add a", [("${X}", "git add a"), ("${X}", "add a")]),
        ("C=add; git $C a", [("", "add a")]),
        ("C='add a'; git $C", [("", "${C}")]),
        ("G='git -C b'; $G add a", [("${G}", "add a")]),
        ("bash -c 'git add a; git commit'", [("", "add a"), ("", "commit")]),
        ("bash -c \"git add 'a\"", [("", "add")]),
        ("env --unset A bash -c 'git add a'", [("", "add a")]),
        ("find . -exec bash -c 'git add a' \\;", [("find", "add a")]),
        ("eval git add a", [("", "add a")]),
        ("sh <<< 'git add a'", [("", "add a")]),
        ("cat <<'EOF' | sh\ngit add a\nEOF", [("", "add a")]),
        ("echo 'git add a' | tee b | sh", [("", "add a")]),
        ("echo git add a | sh $(ls)", [("", "add a")]),
        ("echo 'git add a'; sh", []),
        ("bash x.sh", []),
        ("grep git commit", []),
        ("for word in git commit; do ls; done", []),
        ("git --version", []),
        ("A=1", []),
    ],
)
def test_every_call_of_git_is_read(command: str, expected: list[tuple[str, str]]) -> None:
    calls = guard_bash.git_calls(command, ROOT, ROOT)
    assert [(call.runner, " ".join([call.name, *call.words])) for call in calls] == expected
