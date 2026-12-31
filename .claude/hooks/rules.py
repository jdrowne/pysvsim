import hashlib
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Container, Iterable
from pathlib import Path
from typing import Any

Event = dict[str, Any]

DECISION_LABEL = "needs decision"
RESEARCH_HEADING = "## What each related clause gives"
TEXT_LIMIT = 10000
CUT = "\n[Cut here: Claude Code shows less than 10000 characters of what a hook says.]"
MERGE = (
    "merge-tree",
    "--write-tree",
    "--allow-unrelated-histories",
    "--name-only",
    "--no-messages",
    "-z",
)

CHANGE_RULES = """\
For a change to pysvsim's source or its tests:
- pysvsim does in Python what deltahdl does in C++, and is measured by the same thing: full \
adherence to IEEE 1800-2023.
- ~/IEEE 1800-2023.pdf is the source of truth for SystemVerilog and ~/IEEE 1800.2-2020.pdf for \
UVM; cite clauses and never quote their text.
- A clause number of an older edition, such as the IEEE 1800-2017 ones sv-tests carries, is \
resolved to its 2023 clause first: no number, wording or rule of another edition reaches pysvsim.
- A refactor or lint fix rests on the clauses of the code it touches and keeps their behavior.
- Write the fix for the rule and not for the example that showed it broken.
- Work out what a test expects from the clauses before looking at what pysvsim does, and show \
each form a clause forbids being reported beside its nearest allowed form accepted without a report.
- Read each new test's SystemVerilog as a design IEEE 1800-2023 judges: it must be legal where the \
test expects acceptance.
- A design tried by hand in the scratchpad becomes a test in the same task, one marked xfail where \
pysvsim gets it wrong, once its outcome was read out of the standard twice, by you before you look \
at pysvsim's output and by an lrm-reader agent that sees neither, with the same result. Where the \
standard leaves it open there is no test: a question for a person is filed. \
.claude/hooks/design_tests.py refuses the push until then and says how each design records it."""

LRM_RULES = """\
Claims about a standard:
- Before stating what IEEE 1800-2023 or IEEE 1800.2-2020 requires, allows or forbids, run python3 \
.claude/scripts/lrm.py show <clause> (add --doc 1800.2-2020 for UVM) and find the sentence or \
syntax rule that says it; cite that clause with a § of its own or as Annex X, a plain § meaning \
IEEE 1800-2023 and a UVM clause written 1800.2-2020 §N or UVM §N: the hooks do not read a number \
alone as a clause. A new Subclause("…") that cites a clause not shown whole since the last \
compaction is refused, and so is the message of a commit that changes src/, lib/ or test/ when it \
cites such a clause.
- The diagnostics, comments, code and tests of pysvsim are what is judged, and so are those of \
deltahdl when something is carried over from it; neither is ever the source of a rule.
- Every statement of what pysvsim, a test, a design or a CI run does, in an answer, a summary, an \
interim note, a commit or an issue, is a comparison written out in the same paragraph or item: \
pysvsim does Y (traced or run); the subclause, shown since the last compaction, requires X, \
paraphrased from its sentence; so pysvsim meets it or breaks it, or the case is untested. A clause \
number set beside a claim, as in '§26.3: the name binds to the import' or 'per §6.18', links \
nothing, and the message of a commit that changes pysvsim is refused when it opens a line with a \
clause as its label. No hook checks the rest of this form, so hold to it in every text.
- Open the clause before deciding: a fix, a test's expectation or a design's legality is settled \
only once the clause that governs it has been shown since the last compaction, never from memory \
with the clause looked up afterwards.
- Nothing is inferred: what is claimed rests on sentences read and cited. What two or more of them \
settle together is settled, and is no inference: where one clause says what a construct is and \
another what holds for such a thing, the case is answered though neither names it. Never write \
that the standard does not say after reading only the clause a question starts from. First run \
python3 .claude/scripts/lrm.py related <clause> ... --term <regex> --term <regex>, and show and \
weigh every clause it lists: parents, sisters, children, cousins, those named, those naming, and \
those elsewhere that hold all the terms. A point they leave open together is filed as an issue \
labelled 'needs decision', a label created first when the repository has none, that answers for \
each; it gets no test and no fix until decided.
- pysvsim holds only code that directly supports a clause. Code no sentence backs, such as a \
report of a form no clause forbids, is never written. Code found unbacked, code that runs and does \
something no clause asks for, is filed as an issue labelled 'needs decision', naming the code, the \
tests that assert it and the clauses read; only a person decides whether it is removed."""

DECISION_RULES = f"""\
Whether a question needs a person's decision is settled by research, done before an issue is \
labelled '{DECISION_LABEL}' and again whenever one that has the label is met:
- Run python3 .claude/scripts/lrm.py related <clause> ... --term <regex> --term <regex>, with the \
clause of every construct the question touches and a term for each of the things whose meeting it \
asks about (and again with --doc 1800.2-2020 for a question about UVM). It lists the parent, \
child, sister and cousin clauses, those each names, those that name it, and every clause elsewhere \
that holds all the terms. Weigh by title the sisters it leaves out.
- Show every one whole with lrm.py show, and ask what it says about the question, alone and beside \
the others. What a construct is by one clause, and what another requires of such a thing, answer \
the case together though neither names it. When a clause brings in another construct or term, run \
related again with it added to the others.
- When they settle it, write the answer into the issue with the clauses it rests on, take the \
label off, and work the issue like any other.
- When they leave it open, rewrite the body with a section headed '{RESEARCH_HEADING}' that says \
what each clause gives the question, or that it gives nothing and why, and then why they leave it \
open together. Write that body to a file in a call of its own, and put the label on, though it be \
on already, in the gh issue create or edit that passes the file with --body-file: the hook refuses \
the label until every clause listed has been shown whole and is answered for there. A question no \
clause bears on, such as loosening a hook, carries a line 'No clause: <reason>' instead.
- A body with that section shows the research is done, and the issue is left to the person."""


class GitFailed(RuntimeError):
    pass


def run_git(
    root: Path, args: Iterable[str], fine: Container[int]
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )
    if result.returncode not in fine:
        raise GitFailed(
            f"git {' '.join(args)} exited with status {result.returncode}:"
            f" {result.stderr.strip()[:300]}"
        )
    return result


def git(root: Path, *args: str) -> str:
    return run_git(root, args, (0,)).stdout


def git_says(root: Path, *args: str) -> bool:
    return run_git(root, args, (0, 1)).returncode == 0


def git_names(root: Path, asked: str, *args: str) -> list[str]:
    return git(root, asked, "-z", *args).split("\0")[:-1]


def git_states(root: Path, *args: str) -> dict[str, str]:
    fields = git_names(root, "diff", "--name-status", "--no-renames", *args)
    return dict(zip(fields[1::2], fields[::2]))


def git_merge(root: Path, first: str, other: str) -> tuple[str, list[str]]:
    told = run_git(root, (*MERGE, first, other), (0, 1)).stdout
    tree, *clashing = told.split("\0")[:-1]
    return tree, clashing


def from_home(text: str) -> Path:
    return Path(os.path.expanduser(text))


def same_place(one: Path, other: Path) -> bool:
    return one == other or one.exists() and other.exists() and one.samefile(other)


def place_in(root: Path, path: Path, folders: Iterable[str] = ("",)) -> str | None:
    known = [*folders]
    for around in (path, *path.parents):
        for folder in known:
            if same_place(around, root / folder):
                return (Path(folder) / path.relative_to(around)).as_posix()
    return None


def literal(path: str) -> str:
    return f":(literal){path}"


def read_input() -> Event:
    data: Event = json.load(sys.stdin)
    return data


def from_agent(data: Event) -> bool:
    return bool(data.get("agent_id"))


def project_dir(data: Event) -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or data["cwd"])


def scratch_dir(data: Event) -> Path | None:
    value = data.get("scratchpad_dir")
    return Path(value) if value else None


def stamp_dir(data: Event) -> Path | None:
    scratch = scratch_dir(data)
    return scratch / "hook_stamps" if scratch else None


def first_time(data: Event, key: str) -> bool:
    stamps = stamp_dir(data)
    if stamps is None:
        return True
    stamps.mkdir(parents=True, exist_ok=True)
    mark = stamps / key.replace("/", "__").replace(" ", "_")
    if mark.exists():
        return False
    mark.touch()
    return True


def once(data: Event, blocks: Iterable[str]) -> list[str]:
    return [
        block for block in blocks if first_time(data, hashlib.sha256(block.encode()).hexdigest())
    ]


def clear_stamps(data: Event) -> None:
    stamps = stamp_dir(data)
    if stamps is not None and stamps.is_dir():
        shutil.rmtree(stamps)


def fitted(blocks: Iterable[str]) -> str:
    text = "\n\n".join(blocks)
    return text if len(text) < TEXT_LIMIT else text[: TEXT_LIMIT - len(CUT) - 1] + CUT


def emit_context(event: str, blocks: Iterable[str]) -> None:
    output = {"hookEventName": event, "additionalContext": fitted(blocks)}
    print(json.dumps({"hookSpecificOutput": output}))


def deny(reasons: Iterable[str], blocks: Iterable[str]) -> None:
    output = {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": "\n".join(reasons),
    }
    if blocks:
        output["additionalContext"] = fitted(blocks)
    print(json.dumps({"hookSpecificOutput": output}))
