import ast
import re
from collections.abc import Iterable, Iterator, Mapping
from pathlib import Path

import design_readings
import github
import push_tips
import rules

KINDS = frozenset({".sv", ".svh", ".v", ".vh"})
TEST_FILE = r"test/(?:[\w-]+/)*test_\w+\.py"
MARK = re.compile(
    rf"^// Shown by ({TEST_FILE}(?:::Test\w*)*::test_\w+)(?:, left to #(\d+))?$", re.MULTILINE
)
LEFT_OPEN = re.compile(r"^// Left open to #(\d+)$", re.MULTILINE)
HELD_BACK = frozenset({
    "pytest.mark.skip", "pytest.mark.skipif", "pytest.mark.xfail", "pytest.skip", "pytest.xfail"
})
OPEN = "OPEN"
FIELDS = "state body labels(first: 20) { nodes { name } }"
SHOWN_NAMES = 12
NO_SCRATCH = (
    "This event names no scratchpad, so whether a design tried by hand is left out of the tests is"
    " unknown, and this push of a change to pysvsim waits."
)
UNREAD = (
    "This push changes pysvsim, and these designs in {scratch} have no outcome that two readings"
    " of the standard agree on: {names}. Work out from the clauses, before looking at what pysvsim"
    " does, what they require, and write it in the design in one line: '// Requires: ' and then"
    " prints \"the text\", errors at 3, 5+7 (the line of each error, joined where lines break a"
    " rule only together), accepted, or open where the standard does not settle it. Pass the"
    " designs to python3 .claude/hooks/design_readings.py hand --scratch {scratch}, and start an"
    " lrm-reader agent whose prompt is the paths that prints and nothing else. Where the reader"
    " differs, read the clauses again. An outcome counts once a new reader has agreed with it since"
    " it was last changed and more readers agree with it than differ."
)
UNSHOWN = (
    "This push changes pysvsim, and these designs in {scratch} are in no test of the pushed tree:"
    " {names}. Search test/ for a test that shows the outcome both readings gave, write one where"
    " none does, and commit it before the command that pushes. Then name each such test in the"
    " design, in a line of its own: '// Shown by test/unit/test_file.py::test_name', or, where"
    " pysvsim gets the case wrong and the test is marked xfail or skip, the same line ending in"
    " ', left to #N', with the open issue whose body lists that test. A design whose outcome is"
    f" open gets no test: it says '// Left open to #N', with the open issue labelled"
    f" '{rules.DECISION_LABEL}' that asks the question. Delete a design only when it is no case:"
    " one that is broken, that repeats another, or that turns on what the standard leaves to the"
    " implementation."
)


def in_a_checkout(path: Path, scratch: Path) -> bool:
    around = path.relative_to(scratch).parents
    return any((scratch / folder / ".git").exists() for folder in around)


def designs(scratch: Path) -> dict[str, str]:
    handed = design_readings.folder(scratch)
    return {
        str(path.relative_to(scratch)): design_readings.text_of(path)
        for path in sorted(scratch.rglob("*"))
        if path.suffix in KINDS
        and path.is_file()
        and not path.is_relative_to(handed)
        and not in_a_checkout(path, scratch)
    }


def is_held_back(nodes: Iterable[ast.AST]) -> bool:
    return any(
        isinstance(inner, ast.Attribute) and ast.unparse(inner) in HELD_BACK
        for node in nodes
        for inner in ast.walk(node)
    )


def tests_in(body: Iterable[ast.stmt], place: str, held: bool) -> Iterator[tuple[str, bool]]:
    statements = list(body)
    held = held or is_held_back(
        each
        for each in statements
        if isinstance(each, (ast.Assign, ast.AnnAssign))
        and ast.unparse(each).startswith("pytestmark")
    )
    for each in statements:
        if isinstance(each, ast.ClassDef):
            inside = held or is_held_back(each.decorator_list)
            yield from tests_in(each.body, f"{place}::{each.name}", inside)
        elif isinstance(each, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield f"{place}::{each.name}", held or is_held_back([each])


def written(root: Path, tips: Iterable[str], paths: Iterable[str]) -> dict[str, bool]:
    asked, found = sorted(set(paths)), dict[str, bool]()
    for tip in tips:
        for path in asked:
            shown = rules.run_git(root, ("show", f"{tip}:{path}"), (0, 128))
            try:
                tree = ast.parse(shown.stdout)
            except SyntaxError:
                continue
            found.update(tests_in(tree.body, path, False))
    return found


def open_issues(root: Path, texts: Iterable[str]) -> dict[str, github.Answer]:
    numbers = {
        number
        for text in texts
        for number in (*LEFT_OPEN.findall(text), *(left_to for _, left_to in MARK.findall(text)))
        if number
    }
    if not numbers:
        return {}
    told = github.told_of(root, " ".join(
        f"i{number}: issue(number: {number}) {{ {FIELDS} }}" for number in sorted(numbers)
    ))
    return {
        number: told[f"i{number}"]
        for number in numbers
        if told[f"i{number}"] is not None and told[f"i{number}"]["state"] == OPEN
    }


def is_shown(
    text: str, there: Mapping[str, bool], issues: Mapping[str, github.Answer]
) -> bool:
    marks = MARK.findall(text)
    listed = {
        test
        for test, number in marks
        if number in issues
        and re.search(rf"(?<![\w/]){re.escape(test)}(?!\w)", issues[number]["body"])
    }
    return bool(marks) and all(
        test in there and (test in listed or not there[test]) for test, _ in marks
    )


def is_left_open(text: str, issues: Mapping[str, github.Answer]) -> bool:
    numbers = LEFT_OPEN.findall(text)
    return bool(numbers) and all(
        number in issues
        and rules.DECISION_LABEL in {each["name"] for each in issues[number]["labels"]["nodes"]}
        for number in numbers
    )


def told_short(names: list[str]) -> str:
    more = len(names) - SHOWN_NAMES
    return ", ".join(names[:SHOWN_NAMES]) + (f" and {more} more" if more > 0 else "")


def missing(root: Path, tips: Iterable[str], scratch: Path | None) -> list[str]:
    if scratch is None:
        return [NO_SCRATCH]
    texts = designs(scratch)
    if not texts:
        return []
    told = design_readings.entries(scratch)
    named = [
        test.partition("::")[0] for text in texts.values() for test, _ in MARK.findall(text)
    ]
    there, issues = written(root, tips, named), open_issues(root, texts.values())
    unread, unshown = list[str](), list[str]()
    for name, text in texts.items():
        outcome = design_readings.agreed(told.get(design_readings.key_of(text), []), text)
        if outcome is None:
            unread.append(name)
        elif outcome == design_readings.OPEN:
            unshown += [] if is_left_open(text, issues) else [name]
        else:
            unshown += [] if is_shown(text, there, issues) else [name]
    return [
        said.format(scratch=scratch, names=told_short(names))
        for said, names in ((UNREAD, unread), (UNSHOWN, unshown))
        if names
    ]


def problems(
    data: rules.Event, root: Path, pushes: Iterable[str], commits_too: bool
) -> list[str]:
    tips = push_tips.every_tip(root, pushes)
    if not tips or not (commits_too or push_tips.changes_pysvsim(root, tips)):
        return []
    try:
        return missing(root, tips, rules.scratch_dir(data))
    except github.Unanswered as error:
        return [str(error)]
