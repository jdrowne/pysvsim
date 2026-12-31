import pytest

import guard_bash


def test_heredoc_bodies_are_blanked_and_every_other_line_kept() -> None:
    assert (
        guard_bash.outside_heredocs("cat <<A\nrm\nA\nls\ncat <<B\nrm")
        == "cat <<A\n  \nA\nls\ncat <<B\n  "
    )


@pytest.mark.parametrize(("command", "shown"), [
    ("gh issue close 5", True),
    ("ls; gh issue edit 5", True),
    ("gh issue list", False),
    ("gh run list", False),
    ("cat <<'EOF'\ngh issue view 5\nEOF", False),
])
def test_only_a_command_on_an_issue_shows_the_rules_for_issues(command: str, shown: bool) -> None:
    assert bool(guard_bash.issue_blocks({}, command)) is shown
