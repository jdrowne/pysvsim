import os
import re
import shlex
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path

import citations
import commit_files
import commit_makers
import git_paths
import decisions
import design_tests
import mechanical
import rules
import run_texts
import script_files
import shell_looks
import shell_reader
import shell_steps
import shell_variables
import written_files
from shell_reader import Token
from shell_steps import Shell

COMMAND_START = r"(?:^|[;&|(`]|\b(?:do|then|else)\s)\s*"
CALLS = {
    name: re.compile(
        rf"(?:{COMMAND_START}|['\"]\s*)git\s+(?:-[Cc]\s+\S+\s+)*{name}\b([^;&|\n]*)", re.M
    )
    for name in ("commit", "push")
}
MAKES = re.compile(r"\bgit\b[\s\S]*\b(?:commit|push)\b")
REPEATS = re.compile(
    rf"{COMMAND_START}(?:(?:for|function|select|until|while)\b|[\w-]+\s*\(\s*\))", re.M
)
GH_ISSUE = re.compile(
    r"(?:\S*/)?gh (?:-\S+ (?:[^-\s]\S* )?)*issue (?:create|edit|view|close|reopen|comment)\b"
)
HEREDOC_START = re.compile(r"(?<!<)<<-?(?!<)\s*(['\"]?)([A-Za-z_]\w*)\1")
SHELLS = {"bash", "dash", "eval", "ksh", "sh", "zsh"}
RUNS_NONE = shell_looks.LOOKS | {
    "[", "[[", "case", "eval", "for", "gh", "printf", "select", "test"
}
WRITE_IT_OUT = (
    "Write the path out in full, or in a variable that this command sets to one plain value, so"
    " that the hook can tell which file it is. If it is a source file, show the clauses the change"
    " is held against and declare them with python3 .claude/scripts/lrm.py work first."
)
SHOWN_PATHS = 6


def outside_heredocs(command: str) -> str:
    lines = command.split("\n")
    index = 0
    while index < len(lines):
        delimiters = [found.group(2) for found in HEREDOC_START.finditer(lines[index])]
        index += 1
        for delimiter in delimiters:
            while index < len(lines) and lines[index].strip() != delimiter:
                lines[index] = " " * len(lines[index])
                index += 1
            index += 1
    return "\n".join(lines)


def decision_problems(data: rules.Event, command: str) -> list[str]:
    tokens, broken = shell_reader.attempt(command)
    if broken:
        return decisions.unread_problems(command)
    expanded = shell_variables.Variables(tokens).expanded
    return decisions.problems(data, command, shell_steps.program_calls(tokens), expanded)


def touches_scope(entries: Iterable[citations.Entry]) -> bool:
    return any(citations.reaches(path) for path, _, _, _ in entries)


def scope_commit_problems(
    data: rules.Event, commit: commit_files.Commit, root: Path
) -> list[str]:
    problems = citations.change_problems(data, "The commit")
    if citations.none_reason(data) is not None:
        problems += no_clause_problems(commit, root)
    if commit.unread:
        return problems + [
            "The commit changes pysvsim, and its message could not be read, as when the same"
            " command may write the file it comes from: pass it with -F - and a heredoc."
        ]
    message = "\n\n".join(commit.messages)
    return problems + citations.uncited_work_problems(data, "The commit message", message)


def no_clause_problems(commit: commit_files.Commit, root: Path) -> list[str]:
    unstaged = sorted(filter(citations.reaches, commit.taken))
    if unstaged:
        return [
            f"The commit adds {', '.join(unstaged[:SHOWN_PATHS])} as it runs, so the no-clause"
            " check cannot read them: stage them first, then commit."
        ]
    changes = commit_files.staged(root, commit)
    found = list(dict.fromkeys(mechanical.staged_problems(root, changes)))
    if not found:
        return []
    shown = "; ".join(found[:SHOWN_PATHS])
    more = f"; and {len(found) - SHOWN_PATHS} more" if len(found) > SHOWN_PATHS else ""
    return [
        "The commit is declared with lrm.py work --none, but not every difference in it is"
        f" mechanical: {shown}{more}. Declare the clauses this change rests on instead, or take the"
        " other changes out."
    ]


def commit_findings(data: rules.Event, command: str, root: Path) -> tuple[list[str], bool]:
    try:
        commit = read_commit(data, command, root)
    except commit_files.Unread as error:
        return [str(error)], False
    entries = commit_files.entries(root, commit)
    problems = citations.diff_problems(data, entries)
    if not touches_scope(entries):
        return problems, False
    for message in commit.messages:
        problems += citations.text_problems(data, "The commit message", message)
    return problems + scope_commit_problems(data, commit, root), True


def issue_blocks(data: rules.Event, command: str) -> list[str]:
    tokens, _ = shell_reader.attempt(command)
    if any(GH_ISSUE.match(" ".join(words)) for words in shell_steps.program_words(tokens)):
        return rules.once(data, [rules.LRM_RULES])
    return []


def program_name(word: Token, at: Shell) -> str:
    text = at.variables.filled(word)
    return os.path.basename(word if " " in text else text)


def named_at(words: Iterable[Token], at: Shell, programs: set[str]) -> list[int]:
    names = [program_name(word, at) for word in words]
    if not names or names[0] in RUNS_NONE - programs:
        return []
    found = [place for place, name in enumerate(names) if name in programs][:1]
    return [0, *found] if shell_steps.UNKNOWN in names[0] else found


def runs(
    readings: Iterable[Sequence[Token]], at: Shell, programs: set[str]
) -> Iterator[tuple[str, Sequence[Token]]]:
    found = [(starts, words) for words in readings if (starts := named_at(words, at, programs))]
    for starts, words in sorted(found, key=lambda each: each[0][-1])[:1]:
        program = program_name(words[0], at)
        for start in starts:
            yield program if start or shell_steps.UNKNOWN in program else "", words[start:]


def before(texts: Sequence[str], word: Token) -> tuple[str, ...]:
    return (*texts[:-1], texts[-1][:word.span[0]])


def git_call(
    runner: str, words: Sequence[Token], at: Shell, texts: Sequence[str]
) -> Iterator[commit_files.GitCall]:
    filled = at.variables.filled
    given, rest = git_paths.parts(words[1:])
    folders = [folder for place in git_paths.places(at, given) for folder in place.folders()]
    if rest:
        name, inputs = program_name(rest[0], at), at.command.inputs
        yield commit_files.GitCall(
            name, rest[1:], frozenset(folders), inputs, filled, texts, runner
        )
        ways = at.variables.ways(rest[1:])
        told = [filled(each) for way in ways for each in commit_makers.executed(name, way)]
        for script in dict.fromkeys(told):
            around = (*before(texts, words[0]), script)
            yield from git_calls_in(*run_texts.started(script, at, None), around, f"git {name}")


def handed(words: Sequence[Token], at: Shell, piped: Iterable[str]) -> list[str]:
    name, *given = map(at.variables.filled, words)
    sure = run_texts.handed_on(words, at)
    may_be = [" ".join(given)] if name == "eval" else [*given, *piped]
    told = [text for text in may_be if text in sure or len(text.split()) > 1]
    return told + [text for text in sure if text not in may_be]


def scripted(
    words: Sequence[Token], at: Shell, texts: Sequence[str], by: str
) -> Iterator[commit_files.GitCall]:
    typed = [(text, None) for text in run_texts.python_runs(words, at)]
    for text, file in [*typed, *run_texts.in_files(words, at)]:
        around = (*before(texts, words[0]), text)
        sure = MAKES.search(file.text if file else texts[-1])
        python = file is None or text != file.text
        name = program_name(words[0], at)
        named = file.program if file and shell_steps.UNKNOWN in name else name
        runner = by or (named if python else "")
        for call in git_calls_in(*run_texts.started(text, at, file), around, runner):
            if sure or "$" not in call.name:
                yield call


def may_run_git(words: Sequence[Token], at: Shell, texts: Sequence[str]) -> bool:
    return at.variables.handed or any(
        named_at(reading, at, {"git", *SHELLS}) or any(scripted(reading, at, texts, ""))
        for written in at.variables.written_out(words)
        for reading in shell_steps.program_readings(written)
    )


def git_calls_in(
    shell: Shell, tokens: Iterable[Token], texts: Sequence[str], by: str
) -> Iterator[commit_files.GitCall]:
    piped: list[str] = []
    for at, targets, readings in shell_steps.steps(shell, tokens):
        script_files.keep(targets, readings, at)
        if at is shell and at.operator not in shell_looks.PIPES:
            piped = []
        for runner, words in runs(readings, at, {"git"}):
            if may_run_git(words, at, texts):
                yield from git_call(by or runner, words, at, texts)
        for runner, words in runs(readings, at, SHELLS):
            for inner in handed(words, at, piped):
                around = (*before(texts, words[0]), inner)
                yield from git_calls_in(*run_texts.started(inner, at, None), around, by or runner)
        for words in readings if shell_steps.UNKNOWN not in by else ():
            yield from scripted(words, at, texts, by)
        piped += [" ".join(map(at.variables.filled, words[1:])) for words in readings[:1]]


def git_calls(command: str, cwd: Path, root: Path) -> Iterator[commit_files.GitCall]:
    tokens, _ = shell_reader.attempt(command)
    return git_calls_in(Shell.first(tokens, cwd, root), tokens, (command,), "")


def called(data: rules.Event, command: str, root: Path, name: str) -> list[str]:
    calls = git_calls(command, Path(data.get("cwd") or root), root)
    found = [shlex.join(map(call.filled, call.words)) for call in calls if call.may_be(name)]
    return found + CALLS[name].findall(shell_looks.beside_looks(outside_heredocs(command)))


def read_commit(data: rules.Event, command: str, root: Path) -> commit_files.Commit:
    broken = shell_reader.attempt(command)[1]
    if broken:
        raise commit_files.Unread(f"where the words of this command end, as {broken}")
    cwd = Path(data.get("cwd") or root)
    calls = list(git_calls(command, cwd, root))
    texts = {text for call in calls for text in call.texts}
    run_again = any(REPEATS.search(outside_heredocs(text)) for text in texts)
    order = [*calls, *calls] if run_again else calls
    return commit_files.read(order, root, written_files.written_scope_paths(command, cwd, root))


def write_problems(data: rules.Event, command: str) -> list[str]:
    root = rules.project_dir(data)
    written = written_files.written_scope_paths(command, Path(data.get("cwd") or root), root)
    if not written:
        return []
    more = f" and {len(written) - SHOWN_PATHS} more" if len(written) > SHOWN_PATHS else ""
    shown = ", ".join(written[:SHOWN_PATHS]) + more
    unsure = all(path.endswith(commit_files.UNSURE) for path in written)
    if unsure and citations.change_problems(data, "This command"):
        return [
            f"This command writes {shown}, which may be one of pysvsim's source files."
            f" {WRITE_IT_OUT}"
        ]
    return citations.change_problems(data, f"This command, which writes {shown},")


def agent_problems(data: rules.Event, command: str, root: Path) -> list[str]:
    cwd = Path(data.get("cwd") or root)
    calls = list(git_calls(command, cwd, root))
    makes = any(call.may_be("commit") and commit_files.places(call, root) for call in calls)
    if shell_reader.attempt(command)[1]:
        makes = bool(called(data, command, root, "commit"))
    written = written_files.written_scope_paths(command, cwd, root)
    found = [f"a change to {', '.join(written[:SHOWN_PATHS])}"] if written else []
    found += ["a commit"] if makes or commit_makers.problems(calls, root) else []
    return [citations.AGENT_CHANGE.format(found=" and ".join(found))] if found else []


def main() -> None:
    data = rules.read_input()
    command = (data.get("tool_input") or {}).get("command") or ""
    root = rules.project_dir(data)
    if rules.from_agent(data):
        refused = agent_problems(data, command, root)
        if refused:
            rules.deny(refused, [])
        return
    problems = commit_makers.problems(
        git_calls(command, Path(data.get("cwd") or root), root), root
    )
    scoped = False
    if called(data, command, root, "commit"):
        found, scoped = commit_findings(data, command, root)
        problems += found
    pushes = called(data, command, root, "push")
    problems += design_tests.problems(data, root, pushes, scoped)
    problems += write_problems(data, command)
    undecided = decision_problems(data, command)
    problems = list(dict.fromkeys(problems + undecided))
    if problems:
        rules.deny(problems, [rules.DECISION_RULES] if undecided else [])
        return
    if scoped:
        citations.clear_work(data)
    blocks = issue_blocks(data, command)
    if blocks:
        rules.emit_context("PreToolUse", blocks)


if __name__ == "__main__":
    main()
