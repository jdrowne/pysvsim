import re
from collections.abc import Callable
from pathlib import Path

import pytest

import commit_files
import guard_bash

MAIN = "src/main.py"
SPARE = "src/spare.py"
NEW = "src/new.py"


@pytest.fixture(name="taken")
def fixture_taken(repository: Path) -> Callable[..., set[str]]:
    (repository / MAIN).write_text("int main() { return 1; }\n")
    (repository / NEW).write_text("int a;\n")

    def run(command: str, folder: str = ".", written: tuple[str, ...] = ()) -> set[str]:
        asked = command.replace("/repository", str(repository))
        calls = guard_bash.git_calls(asked, repository / folder, repository)
        return commit_files.taken_in(calls, repository, written)

    return run


@pytest.mark.parametrize("name", ["add", "stage"])
@pytest.mark.parametrize(
    "arguments",
    [
        "-A",
        "-Av",
        "--all",
        "-u",
        "-fu",
        "--update",
        "-p",
        "-e",
        "--interactive",
        ".",
        "src",
        "src/",
        "/repository/src",
        "'src/*.py'",
        "'src/[mn]*'",
        ":/src",
    ],
)
def test_an_add_takes_in_every_changed_file_it_covers(
    taken: Callable[..., set[str]], name: str, arguments: str
) -> None:
    assert taken(f"git {name} {arguments}") == {MAIN, NEW}


def test_an_add_takes_in_the_file_the_disk_gives_for_the_name(
    taken: Callable[..., set[str]], other_source: str
) -> None:
    assert taken(f"git add {other_source}") == {MAIN}


def test_an_add_under_the_home_of_an_unknown_user_takes_in_the_file_named_so(
    taken: Callable[..., set[str]],
) -> None:
    assert taken("git add ~nosuchuser/x") == {"~nosuchuser/x"}


@pytest.mark.parametrize(
    "command",
    [
        "git commit -a",
        "git commit -am x",
        "git commit --all",
        "git commit -p",
        "git commit --interactive",
        "git commit .",
        "git commit -m x src",
        "git commit -m x -- src/",
        "git commit -i src",
        "git commit --only 'src/*.py'",
        "git commit :/src",
        "cd src && git commit -a",
        "cd src && git commit .",
        "git -C src commit -a",
        "cd / && git --git-dir=/repository/.git --work-tree=/repository commit -a",
        "cd / && GIT_DIR=/repository/.git GIT_WORK_TREE=/repository git commit -a",
        "cd $D && git commit -a",
    ],
)
def test_a_commit_takes_in_every_changed_file_that_git_knows(
    taken: Callable[..., set[str]], command: str
) -> None:
    assert taken(command) == {MAIN}


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        (f"git commit {MAIN}", {MAIN}),
        (f"git commit -p {MAIN}", {MAIN}),
        (f"git add ./src/../{MAIN} src/none.py", {MAIN, "src/none.py"}),
        (f"git add /repository/{MAIN}", {MAIN}),
        (f"F={MAIN}; git add $F", {MAIN}),
        (f"cd $D && git add /repository/{MAIN}", {MAIN}),
        ("cd src && git add main.py", {MAIN}),
        ("cd src; git add main.py", {MAIN, "main.py"}),
        ("git -C src add main.py", {MAIN}),
        ("mkdir src/deep && cd src/deep && git add low.py", {"src/deep/low.py"}),
        ("mkdir src/deep && cd src/deep && git add '*.py'", set()),
        (f"git add {MAIN} && git commit README.md", {MAIN, "README.md"}),
        ("cd src && bash -c 'git add main.py'", {MAIN}),
        ("bash -c 'cd src && git add main.py'", {MAIN}),
        (f"F={MAIN}; bash -c \"git add $F\"", {MAIN}),
        (f"F=README.md; bash -c 'F={MAIN}; git add $F'", {MAIN}),
    ],
)
def test_a_file_is_taken_in_by_its_name_whether_or_not_it_changed(
    taken: Callable[..., set[str]], command: str, expected: set[str]
) -> None:
    assert taken(command) == expected


def test_a_name_is_read_from_the_folder_the_command_starts_in(
    taken: Callable[..., set[str]],
) -> None:
    assert taken("git commit main.py", "src") == {MAIN}


@pytest.mark.parametrize(
    "command",
    [
        "git commit -m x",
        f"git commit -F {MAIN}",
        f"git diff {MAIN}",
        "git add /elsewhere/main.py",
        "git add ..",
        "git -C / add -A",
        "git -C / add $F",
    ],
)
def test_nothing_of_the_repository_is_taken_in(
    taken: Callable[..., set[str]], command: str
) -> None:
    assert taken(command) == set()


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("git commit -a", {MAIN, SPARE}),
        ("git add -A", {MAIN, NEW, SPARE}),
        ("git commit src", {MAIN, SPARE}),
        ("git commit '*.py'", {MAIN, SPARE}),
        ("git commit scripts README.md", {"README.md"}),
        ("git commit -m x", set()),
    ],
)
def test_a_file_the_command_writes_itself_counts_as_changed(
    taken: Callable[..., set[str]], command: str, expected: set[str]
) -> None:
    assert taken(command, written=(SPARE,)) == expected


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("git commit -a", {MAIN, "src"}),
        ("git add src", {MAIN, NEW, "src"}),
        ("git add src/unit", {"src/unit"}),
        (f"git add {SPARE}", {SPARE}),
        ("git add scripts", set()),
    ],
)
def test_a_folder_the_command_writes_as_a_whole_counts_as_changed(
    taken: Callable[..., set[str]], repository: Path, command: str, expected: set[str]
) -> None:
    (repository / "src/unit").mkdir()
    assert taken(command, written=("src",)) == expected


@pytest.mark.parametrize("unsure", [
    "${F} (a path the hook cannot resolve)",
    "main.py (from a folder the hook cannot resolve)",
    "the files of a patch the hook cannot read",
])
@pytest.mark.parametrize(
    ("command", "name"),
    [
        ("git commit -a", "commit"),
        ("git add -A", "add"),
        ("git add .", "add"),
        ("git add src", "add"),
        ("git commit test", "commit"),
        ("git add '*.py'", "add"),
    ],
)
def test_a_file_written_under_a_name_the_hook_cannot_tell_is_said_to_be_unknown(
    taken: Callable[..., set[str]], command: str, name: str, unsure: str
) -> None:
    told = f"which files this command writes for git {name} to take in: {unsure}"
    with pytest.raises(commit_files.Unread, match=re.escape(told)):
        taken(command, written=(SPARE, unsure))


@pytest.mark.parametrize(
    ("command", "expected"),
    [("git commit -m x", set()), (f"git add {SPARE}", {SPARE}), ("git add scripts", set())],
)
def test_a_commit_that_cannot_take_an_unknown_file_in_goes_through(
    taken: Callable[..., set[str]], command: str, expected: set[str]
) -> None:
    assert taken(command, written=("${F} (a path the hook cannot resolve)",)) == expected


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("git commit $F", "which files ${F} names in git commit"),
        ('git add -- "$F/main.py"', "which files ${F}/main.py names in git add"),
        ("git add $(ls)", "which files $() names in git add"),
        ("F=a; bash -c 'git add $F'", "which files ${F} names in git add"),
        ("ls | xargs git add", "which files xargs names in git add"),
        ("$G commit -m x", "which files ${G} names in git commit"),
        ("git $C -m x", "what git ${C} does"),
        ("for f in a b; do git add $f; done", "which files ${f} names in git add"),
        ("git commit src/{main,spare}.py", "which files src/{main,spare}.py names"),
        ("git commit src/a{1..3}.py", "which files src/a{1..3}.py names"),
        ("O=-a; git commit $O", "which files -a names in git commit"),
        ("git commit --pathspec-from-file=x", "which files git commit --pathspec-from-file names"),
        ("git add --pathspec-from-file x", "which files git add --pathspec-from-file names"),
        ("cd $D; git commit main.py", "which folder git commit runs in, and so which file main."),
        ("git -C $D add '*.py'", "which folder git add runs in, and so which file *.py is"),
    ],
)
def test_a_file_the_hook_cannot_tell_is_said_to_be_unknown(
    taken: Callable[..., set[str]], command: str, expected: str
) -> None:
    with pytest.raises(commit_files.Unread, match=re.escape(f"The hook cannot tell {expected}")):
        taken(command)


@pytest.mark.parametrize(
    "command",
    [
        "git commit -F message.txt",
        "git commit -aF message.txt",
        "git commit --file=message.txt",
        "cd src && git commit -F ../message.txt",
        "git -C src commit -F ../message.txt",
        "cd $D && git commit -F message.txt",
    ],
)
def test_a_message_file_is_read_from_the_folder_git_runs_in(repository: Path, command: str) -> None:
    (repository / "message.txt").write_text("A title\n")
    call = next(guard_bash.git_calls(command, repository, repository))
    assert commit_files.message(call, repository) == "A title\n"


def test_a_message_file_that_is_not_there_gives_no_message(repository: Path) -> None:
    command = "git commit -F message.txt"
    call = next(guard_bash.git_calls(command, repository, repository))
    assert commit_files.message(call, repository) is None
