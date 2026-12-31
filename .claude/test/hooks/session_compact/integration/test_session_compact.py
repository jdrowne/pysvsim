from collections.abc import Callable
from pathlib import Path

import pytest

import citations
import rules
import session_compact


@pytest.fixture(name="empty")
def fixture_empty(run_hook: Callable[..., str], scratch: Path) -> Callable[..., str]:
    def run(source: str = "compact", agent_id: str = "") -> str:
        event = {"source": source, "scratchpad_dir": str(scratch), "agent_id": agent_id}
        return run_hook("session_compact.py", event)

    return run


@pytest.mark.parametrize(
    ("source", "said"), [("compact", f"{session_compact.FORGOTTEN}\n"), ("clear", "")]
)
def test_only_a_compaction_says_what_is_forgotten(
    empty: Callable[..., str], source: str, said: str
) -> None:
    assert empty(source) == said


@pytest.mark.parametrize("source", ["compact", "clear"])
@pytest.mark.parametrize(
    ("agent_id", "left"), [("a1", {(citations.DEFAULT_DOC, "6.18")}), ("", set())]
)
def test_an_emptied_context_forgets_the_clauses_of_the_session_alone(
    empty: Callable[..., str],
    declare: Callable[..., rules.Event],
    source: str,
    agent_id: str,
    left: set[citations.Clause],
) -> None:
    event = declare("6.18")
    empty(source, agent_id)
    assert [citations.read_clauses(event), citations.declared(event)] == [left, left]
