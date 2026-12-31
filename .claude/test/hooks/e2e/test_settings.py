import json
import os
import re
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

import lrm

CLAUDE = Path(__file__).resolve().parents[3]
SETTINGS = json.loads((CLAUDE / "settings.json").read_text())["hooks"]
COMMANDS = [
    (event, entry["matcher"], hook["command"])
    for event, entries in SETTINGS.items()
    for entry in entries
    for hook in entry["hooks"]
]
MAIN = "src/main.py"
INDEX = lrm.index_path("1800-2023").relative_to(Path.home())
SHOWN = (
    "=== IEEE 1800-2023 §6.18 A title (part 1 of 1)\nA line\n"
    "[lrm-read 1800-2023 6.18 part 1/1 lines 1]\n"
)
DECLARED = "[lrm-work 1800-2023 6.18]\n"
Send = Callable[..., list[dict[str, Any]]]


@pytest.fixture(name="send")
def fixture_send(
    repository: Path, scratch: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Send:
    monkeypatch.chdir(repository)
    shutil.copytree(CLAUDE / "hooks", repository / ".claude/hooks")
    index = tmp_path / "home" / INDEX
    index.parent.mkdir(parents=True)
    index.write_text(json.dumps({"6.18": {}}))
    environment = {**os.environ, "HOME": str(tmp_path / "home")}

    def run(name: str, subject: str, **event: Any) -> list[dict[str, Any]]:
        told = {"cwd": str(repository), "scratchpad_dir": str(scratch), "tool_name": subject}
        printed = [
            subprocess.run(
                ["bash", "-c", command],
                input=json.dumps({**told, **event}),
                capture_output=True,
                text=True,
                check=True,
                env=environment,
            ).stdout
            for hooked, matcher, command in COMMANDS
            if hooked == name and (matcher == "*" or re.fullmatch(matcher, subject))
        ]
        return [json.loads(each)["hookSpecificOutput"] for each in printed if each.strip()]

    return run


@pytest.fixture(name="refused")
def fixture_refused(send: Send) -> Callable[..., bool]:
    def ask(tool: str, **tool_input: Any) -> bool:
        answers = send("PreToolUse", tool, tool_input=tool_input)
        return any(each.get("permissionDecision") == "deny" for each in answers)

    return ask


def show_and_declare(send: Send) -> None:
    for printed in (SHOWN, DECLARED):
        send("PostToolUse", "Bash", tool_input={}, tool_response={"stdout": printed})


@pytest.mark.parametrize(("tool", "tool_input"), [
    ("Bash", {"command": "ls"}),
    ("Edit", {"file_path": "README.md"}),
    ("Write", {"file_path": "/elsewhere/a.py", "content": "A = 1\n"}),
])
def test_an_ordinary_call_goes_through(
    refused: Callable[..., bool], tool: str, tool_input: dict[str, str]
) -> None:
    assert not refused(tool, **tool_input)


@pytest.mark.parametrize(("tool", "tool_input"), [
    ("Bash", {"command": f"echo 'A = 1' > {MAIN}"}),
    ("Edit", {"file_path": MAIN, "old_string": "0", "new_string": "1"}),
    ("Write", {"file_path": MAIN, "content": "A = 1\n"}),
])
def test_a_source_file_changes_only_once_its_clause_is_shown_and_declared(
    send: Send,
    refused: Callable[..., bool],
    tool: str,
    tool_input: dict[str, str],
) -> None:
    before = refused(tool, **tool_input)
    show_and_declare(send)
    assert [before, refused(tool, **tool_input)] == [True, False]


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Change it", True),
        ("§6.18: a name is declared", True),
        ("pysvsim took any name; §6.18 has each declared first, so it reports the rest", False),
    ],
)
def test_a_commit_says_how_the_change_compares_with_its_clause(
    send: Send, refused: Callable[..., bool], repository: Path, message: str, expected: bool
) -> None:
    show_and_declare(send)
    (repository / MAIN).write_text("VALUE = 1\n")
    assert refused("Bash", command=f"git commit -am '{message}'") is expected


@pytest.mark.parametrize(
    ("tool", "tool_input", "expected"),
    [
        ("Read", {"file_path": MAIN}, False),
        ("Bash", {"command": f"grep -n VALUE {MAIN}"}, False),
        ("Bash", {"command": "git stash"}, True),
        ("Edit", {"file_path": "README.md", "old_string": "A", "new_string": "B"}, True),
    ],
)
def test_an_agent_looks_and_changes_nothing(
    send: Send, tool: str, tool_input: dict[str, str], expected: bool
) -> None:
    answers = send("PreToolUse", tool, tool_input=tool_input, agent_id="a1", agent_type="any")
    assert any(each.get("permissionDecision") == "deny" for each in answers) is expected


def test_a_design_holds_the_push_until_a_reader_agrees_and_a_test_shows_it(
    send: Send,
    refused: Callable[..., bool],
    repository: Path,
    scratch: Path,
    git: Callable[..., str],
) -> None:
    def run(*arguments: str) -> str:
        command = ["python3", ".claude/hooks/design_readings.py", *arguments]
        return subprocess.run(command, capture_output=True, text=True, check=True).stdout

    (repository / MAIN).write_text("VALUE = 1\n")
    git(repository, "commit", "--quiet", "--all", "--message", "Change it")
    design = scratch / "one.sv"
    design.write_text(
        "// Requires: accepted\n// Shown by test/unit/test_main.py::test_main\n"
        "module top; endmodule\n"
    )
    push = {"command": "git push origin main"}
    steps = [refused("Bash", **push)]
    copy = run("hand", "--scratch", str(scratch), str(design)).strip()
    steps.append(refused("Agent", subagent_type="lrm-reader", prompt=f"{copy} is accepted"))
    steps.append(refused("Agent", subagent_type="lrm-reader", prompt=copy))
    for printed in (SHOWN, run("read", copy, "accepted", "--clause", "6.18")):
        response = {"stdout": printed}
        send("PostToolUse", "Bash", agent_id="a1", agent_type="lrm-reader", tool_response=response)
    assert [*steps, refused("Bash", **push)] == [True, True, False, False]


def test_a_clear_forgets_what_was_declared(send: Send, refused: Callable[..., bool]) -> None:
    show_and_declare(send)
    send("SessionStart", "clear", source="clear")
    assert refused("Bash", command=f"rm {MAIN}")
