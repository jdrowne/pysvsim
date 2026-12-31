import json
import time
from collections.abc import Callable
from pathlib import Path

import pytest

import design_readings
import design_tests

BODY = "module top; endmodule\n"
MAIN = "test/unit/test_main.py::test_main"
STOPS = "test/unit/test_main.py::test_stops"
HELD_BACK = f"// Shown by {STOPS}, left to #70\n"
UNREAD = "agree on: k/one.sv."
UNSHOWN = "pushed tree: k/one.sv."
ACCEPTED = "// Requires: accepted\n"
OPEN = "// Requires: open\n"
XFAIL = "\n\n@pytest.mark.xfail(strict=True)\ndef test_stops() -> None:\n    assert False\n"


@pytest.fixture(name="read_alike")
def fixture_read_alike(scratch: Path) -> Callable[[Path], None]:
    def agree(design: Path) -> None:
        text = design_readings.text_of(design)
        said, key = design_readings.REQUIRES.findall(text)[0], design_readings.key_of(text)
        for by in (design_readings.SESSION, "a1"):
            design_readings.note(scratch, {"key": key, "by": by, "said": said, "outcome": said})

    return agree


@pytest.fixture(name="tested")
def fixture_tested(repository: Path, git: Callable[..., str]) -> Path:
    with (repository / "test/unit/test_main.py").open("a") as tests:
        tests.write(XFAIL)
    (repository / "test/unit/test_broken.py").write_text("def test_main(:\n")
    git(repository, "add", "--all")
    git(repository, "commit", "--quiet", "--message", "Test more")
    return repository


@pytest.fixture(name="left")
def fixture_left(
    tested: Path, scratch: Path, read_alike: Callable[[Path], None]
) -> Callable[..., str]:
    def ask(notes: str, name: str = "k/one.sv") -> str:
        design = scratch / name
        design.parent.mkdir(parents=True, exist_ok=True)
        design.write_text(notes + BODY)
        if design_readings.REQUIRES.search(notes):
            read_alike(design)
        return "\n".join(design_tests.missing(tested, ["HEAD"], scratch))

    return ask


@pytest.fixture(name="issue")
def fixture_issue(program: Callable[[str, str], Path]) -> Callable[..., None]:
    def leave(body: str = "", state: str = "OPEN", label: str = "bug") -> None:
        labels = {"nodes": [{"name": label}]}
        held = {"data": {"repository": {"i70": {"state": state, "body": body, "labels": labels}}}}
        program("gh", f"print({json.dumps(json.dumps(held))})")

    return leave


@pytest.mark.parametrize("notes", ["", f"// Shown by {MAIN}\n"])
def test_a_design_nobody_read_is_held(left: Callable[..., str], notes: str) -> None:
    assert UNREAD in left(notes)


@pytest.mark.parametrize(
    ("notes", "expected"),
    [
        ("", True),
        (f"// Shown by {MAIN}\n", False),
        ("// Shown by test/unit/test_other.py::test_main\n", True),
        ("// Shown by test/unit/test_broken.py::test_main\n", True),
        ("// Shown by test/unit/test_main.py::TestMain::test_main\n", True),
        (f"// Shown by {MAIN}\n// Shown by {MAIN}_more\n", True),
        (f"// Shown by {STOPS}\n", True),
    ],
)
def test_a_design_read_alike_is_held_until_every_test_it_names_is_in_the_tree(
    left: Callable[..., str], notes: str, expected: bool
) -> None:
    assert (UNSHOWN in left(ACCEPTED + notes)) is expected


def test_a_test_that_is_not_committed_is_in_no_pushed_tree(
    left: Callable[..., str], repository: Path
) -> None:
    (repository / "test/unit/test_new.py").write_text("def test_new() -> None:\n    pass\n")
    assert UNSHOWN in left(f"{ACCEPTED}// Shown by test/unit/test_new.py::test_new\n")


@pytest.mark.parametrize(
    ("body", "state", "expected"),
    [
        (f"- [ ] it stops: `{STOPS}`\n", "OPEN", False),
        (f"- [ ] it stops: `{STOPS}[7]`\n", "OPEN", False),
        (f"- [ ] it stops: `{STOPS}`\n", "CLOSED", True),
        (f"- [ ] it stops: `{STOPS}_later`\n", "OPEN", True),
        (f"- [ ] it stops: `other/{STOPS}`\n", "OPEN", True),
    ],
)
def test_a_test_held_back_is_listed_by_the_open_issue_named_with_it(
    left: Callable[..., str], issue: Callable[..., None], body: str, state: str, expected: bool
) -> None:
    issue(body, state)
    assert (UNSHOWN in left(ACCEPTED + HELD_BACK)) is expected


@pytest.mark.parametrize(
    ("notes", "label", "expected"),
    [
        ("// Left open to #70\n", "needs decision", False),
        ("// Left open to #70\n", "bug", True),
        (f"// Shown by {MAIN}\n", "needs decision", True),
    ],
)
def test_a_design_the_standard_leaves_open_waits_for_a_decision_without_a_test(
    left: Callable[..., str], issue: Callable[..., None], notes: str, label: str, expected: bool
) -> None:
    issue(label=label)
    assert (UNSHOWN in left(OPEN + notes)) is expected


def test_an_issue_that_does_not_exist_lists_no_test(
    left: Callable[..., str], program: Callable[[str, str], Path]
) -> None:
    told = {"data": {"repository": {"i70": None}}, "errors": [{"type": "NOT_FOUND"}]}
    program("gh", f"print({json.dumps(json.dumps(told))})")
    assert UNSHOWN in left(ACCEPTED + HELD_BACK)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("one.v", True),
        ("one.svh", True),
        ("a/one.vh", True),
        ("one.txt", False),
        ("readings/one.sv", False),
        ("copy/test/one.sv", False),
    ],
)
def test_every_file_of_systemverilog_but_a_copy_is_a_design(
    left: Callable[..., str], scratch: Path, name: str, expected: bool
) -> None:
    (scratch / "copy/.git").mkdir(parents=True)
    assert (f"agree on: {name}." in left("", name)) is expected


def test_an_event_without_a_scratchpad_is_told_of(repository: Path) -> None:
    assert design_tests.missing(repository, ["HEAD"], None) == [design_tests.NO_SCRATCH]


@pytest.fixture(name="held")
def fixture_held(tested: Path, scratch: Path) -> Callable[..., str]:
    def ask(push: str, commits_too: bool = False, notes: str = "") -> str:
        (scratch / "one.sv").write_text(notes + BODY)
        event = {"scratchpad_dir": str(scratch)}
        return "\n".join(design_tests.problems(event, tested, [push], commits_too))

    return ask


@pytest.mark.parametrize(
    ("push", "commits_too", "expected"),
    [
        (" origin main", False, True),
        (" origin origin/main:main", False, False),
        (" origin origin/main:main", True, True),
        (" origin main:other", True, False),
    ],
)
def test_a_design_holds_a_push_to_main_that_changes_pysvsim(
    held: Callable[..., str], push: str, commits_too: bool, expected: bool
) -> None:
    assert bool(held(push, commits_too)) is expected


def test_a_push_is_held_while_github_does_not_answer(
    held: Callable[..., str],
    program: Callable[[str, str], Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(time, "sleep", lambda _: None)
    program("gh", "sys.exit('no network')")
    assert held(" origin main", notes="// Left open to #70\n").startswith("GitHub did not say")
