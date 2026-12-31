import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

import citations
import guard_bash
import rules

MAIN = "src/main.py"
CITED = "Change it\n\nUnder §6.18 a name needs a declaration.\n"
FORMS = (
    "git {}",
    "A=1 git {}",
    "env A=1 git {}",
    "env --unset A git {}",
    "time git {}",
    "{{ git {}; }}",
    "if git {}; then ls; fi",
    "while ! git {}; do ls; done",
    "f() {{ git {}; }}; f",
    "git --no-pager {}",
    "/usr/bin/git {}",
    "G=git; $G {}",
    "bash -c 'git {}'",
    "bash <<'EOF'\ngit {}\nEOF",
    "cat <<'EOF' | sh\ngit {}\nEOF",
    "echo 'git {}' | sh",
    "eval git {}",
    "eval 'git {}'",
)
HANDED = (
    "ls | xargs git {}",
    "find . -exec git {} \\;",
    "ls | xargs sh -c 'git {}'",
    "$G {}",
    "$X git {}",
    "G='git -C .'; $G {}",
    "g() {{ git \"$@\"; }}; g {}",
    "$SHELL -c 'git {}'",
    "su me -c 'git {}'",
    "python3 -c '; git {}'",
    "python3 -c 'import os; os.system(\"git {}\")'",
)
pytestmark = pytest.mark.usefixtures("clauses")


@pytest.fixture(name="commit")
def fixture_commit(
    reasons: Callable[..., str], repository: Path, git: Callable[..., str]
) -> Callable[..., str]:
    def run(
        files: dict[str, str | None],
        message: str = "Change it",
        command: str = "git commit -F - <<'EOF'\n{}\nEOF",
    ) -> str:
        for name, text in files.items():
            if text is None:
                (repository / name).unlink()
            else:
                (repository / name).parent.mkdir(parents=True, exist_ok=True)
                (repository / name).write_text(text)
        git(repository, "add", "--all")
        return reasons(command.format(message))

    return run


@pytest.fixture(name="committed")
def fixture_committed(
    commit: Callable[..., str], repository: Path, git: Callable[..., str]
) -> Callable[[str, str, str], None]:
    def run(name: str, text: str, message: str) -> None:
        commit({name: text})
        git(repository, "commit", "--quiet", "--message", message)

    return run


@pytest.mark.parametrize(
    "command", ["ls", "gh run list", "", f"git restore --staged {MAIN}", "git am -h"]
)
def test_an_ordinary_command_gets_no_answer(
    bash: Callable[..., dict[str, Any]], command: str
) -> None:
    assert bash(command) == {}


def test_a_change_to_a_source_file_is_refused_until_a_clause_is_declared(
    reasons: Callable[..., str],
) -> None:
    assert f"which writes {MAIN}, changes pysvsim, and no clause is declared" in reasons(
        f"rm {MAIN}"
    )


def test_a_change_to_a_source_file_is_allowed_once_a_clause_is_declared(
    bash: Callable[..., dict[str, Any]], declare: Callable[..., dict[str, Any]]
) -> None:
    declare("6.18")
    assert bash(f"sed -i '' s/0/1/ {MAIN}") == {}


@pytest.mark.parametrize("command", ["rm $D/main.py", "cd $D; rm main.py"])
def test_a_path_the_hook_cannot_tell_is_refused_with_what_to_write(
    reasons: Callable[..., str], command: str
) -> None:
    assert reasons(command).endswith(guard_bash.WRITE_IT_OUT)


def test_a_command_is_read_from_the_folder_claude_code_names(
    reasons: Callable[..., str], repository: Path
) -> None:
    assert f"which writes {MAIN}," in reasons("rm main.py", cwd=str(repository / "src"))


def test_a_path_the_hook_cannot_tell_is_allowed_once_a_clause_is_declared(
    bash: Callable[..., dict[str, Any]], declare: Callable[..., dict[str, Any]]
) -> None:
    declare("6.18")
    assert bash("rm $D/main.py") == {}


def test_only_the_first_files_of_a_long_list_are_named(reasons: Callable[..., str]) -> None:
    assert "src/5.py and 2 more, changes pysvsim" in reasons(
        "rm " + " ".join(f"src/{n}.py" for n in range(8))
    )


def test_a_list_that_just_fits_is_named_whole(reasons: Callable[..., str]) -> None:
    assert "src/5.py, changes pysvsim" in reasons(
        "rm " + " ".join(f"src/{n}.py" for n in range(6))
    )


def test_a_citation_outside_the_source_files_is_not_checked(commit: Callable[..., str]) -> None:
    assert commit({"README.md": 'Subclause("99.9")\n'}) == ""


@pytest.mark.parametrize(
    ("command", "refused"),
    [
        ("git apply change.patch", True),
        ("git -C src apply ../change.patch", True),
        ("cd src; git apply ../change.patch", True),
        ("git apply notes.patch", False),
        ("patch README.md change.patch", True),
        ("patch -p1 < change.patch", True),
        ("patch -p1 -i change.patch", True),
    ],
)
def test_a_patch_file_is_read_for_the_files_it_changes(
    reasons: Callable[..., str], repository: Path, command: str, refused: bool
) -> None:
    (repository / "change.patch").write_text(f"--- a/{MAIN}\n+++ b/{MAIN}\n")
    (repository / "notes.patch").write_text("--- a/README.md\n+++ b/README.md\n")
    assert bool(reasons(command)) is refused


@pytest.mark.parametrize(
    ("files", "expected"),
    [
        ({MAIN: "VALUE = 1\n"}, "no clause is declared for the change"),
        (
            {MAIN: 'A = Subclause("6.18");\n'},
            'src/main.py (Subclause("6.18")) cites §6.18, which has not been shown',
        ),
        (
            {MAIN: 'A = Subclause("99.9");\n'},
            "cites §99.9, which IEEE 1800-2023 does not have. Check the number",
        ),
        (
            {MAIN: 'A = Subclause("5.3");\n'},
            "IEEE 1800.2-2020 has it: cite it as 1800.2-2020 §5.3",
        ),
    ],
)
def test_a_commit_is_refused_for_what_its_files_hold(
    commit: Callable[..., str], files: dict[str, Any], expected: str
) -> None:
    assert expected in commit(files)


def test_a_commit_that_cites_its_declared_clause_is_allowed(
    commit: Callable[..., str], declare: Callable[..., dict[str, Any]]
) -> None:
    declare("6.18")
    assert commit({MAIN: "VALUE = 1\n"}, CITED) == ""


def test_a_commit_uses_up_its_declaration(
    commit: Callable[..., str], declare: Callable[..., dict[str, Any]]
) -> None:
    event = declare("6.18")
    commit({MAIN: "VALUE = 1\n"}, CITED)
    assert citations.declared(event) == set()


def test_a_commit_that_leaves_out_its_declared_clause_is_refused(
    commit: Callable[..., str], declare: Callable[..., dict[str, Any]]
) -> None:
    declare("6.18", "26.3")
    assert "does not cite the declared §26.3" in commit({MAIN: "VALUE = 1\n"}, CITED)


def test_a_commit_of_a_source_file_whose_message_cannot_be_read_is_refused(
    commit: Callable[..., str], declare: Callable[..., dict[str, Any]]
) -> None:
    declare("6.18")
    assert "its message could not be read" in commit(
        {MAIN: "VALUE = 1\n"}, command="git commit"
    )


@pytest.mark.parametrize(("command", "refused"), [
    ("git add -A && git commit -m a", True),
    ("git add --all && git commit -m a", True),
    ("git add -u && git commit -m a", True),
    ("git add --update && git commit -m a", True),
    ("git add . && git commit -m a", True),
    ("git add src && git commit -m a", True),
    (f"git add {MAIN} && git commit -m a", True),
    ("git add /repository/src/main.py && git commit -m a", True),
    ("git add /elsewhere/main.py && git commit -m a", False),
    ("git add -p README.md && git commit -m a", False),
    ("git add -Av && git commit -m a", True),
    ("git stage src && git commit -m a", True),
    ("git add 'src/*.py' && git commit -m a", True),
    (f"F={MAIN}; git add $F && git commit -m a", True),
    ("cd src && git add main.py && git commit -m a", True),
    ("git -C src add main.py && git commit -m a", True),
    ("git commit -a -m a", True),
    ("git commit -am a", True),
    ("git commit --all -m a", True),
    ("git commit -p -m a", True),
    ("git commit --interactive -m a", True),
    (f"git commit -m a {MAIN}", True),
    (f"git commit {MAIN} -m a", True),
    (f"git commit -m a -- {MAIN}", True),
    (f"git commit -m a -i {MAIN}", True),
    (f"git commit --include {MAIN} -m a", True),
    (f"git commit -o {MAIN} -m a", True),
    (f"git commit -m a --only {MAIN}", True),
    ("git commit -m a src", True),
    ("git commit -m a .", True),
    ("git commit -m a 'src/*.py'", True),
    (f"F={MAIN}; git commit -m a $F", True),
    ("cd src && git commit -m a main.py", True),
    ("git -C src commit -m a main.py", True),
    ("git commit -m a README.md", False),
    (f"git commit -m {MAIN}", False),
    (f"git commit -F {MAIN}", False),
    (f"git commit -C {MAIN}", False),
    (f"git commit --author {MAIN} -m a", False),
    ("git commit -m a", False),
    ("git --version && git commit -m a", False),
])
def test_a_commit_is_checked_with_the_files_it_takes_in_as_it_runs(
    reasons: Callable[..., str], repository: Path, command: str, refused: bool
) -> None:
    (repository / MAIN).write_text("VALUE = 1\n")
    asked = command.replace("/repository", str(repository))
    assert ("no clause is declared for the change" in reasons(asked)) is refused


def test_a_file_the_commit_deletes_has_nothing_to_check(
    reasons: Callable[..., str], repository: Path
) -> None:
    (repository / "README.md").unlink()
    assert reasons("git add README.md && git commit -m a") == ""


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("rm --quiet src/spare.py", "no clause is declared for the change"),
        ("mv src/spare.py spare.py", "no clause is declared for the change"),
        ("rm --quiet README.md", ""),
        ("mv README.md read.md", ""),
    ],
)
def test_a_commit_that_takes_a_source_file_away_changes_pysvsim(
    reasons: Callable[..., str],
    repository: Path,
    git: Callable[..., str],
    command: str,
    expected: str,
) -> None:
    git(repository, *command.split())
    said = reasons("git commit -m 'Drop it'")
    assert (expected in said, bool(said)) == (True, bool(expected))


@pytest.fixture(name="amend")
def fixture_amend(
    committed: Callable[[str, str, str], None], reasons: Callable[..., str]
) -> Callable[..., str]:
    def run(message: str, arguments: str, name: str = MAIN) -> str:
        committed(name, "VALUE = 1\n", message)
        return reasons(f"git commit --amend {arguments}")

    return run


@pytest.mark.parametrize(
    ("message", "arguments", "expected"),
    [
        (CITED, "", ""),
        (CITED, "--no-edit", ""),
        (CITED, "-m 'Change it'", "does not cite the declared §6.18"),
        (CITED, f"-m '{CITED}Under §99.9 too.'", "§99.9"),
        ("Change it", "", "does not cite the declared §6.18"),
        ("Change it", "--no-edit", "does not cite the declared §6.18"),
        ("Change it", f"-m '{CITED}'", ""),
    ],
)
def test_an_amended_commit_of_pysvsim_is_judged_by_its_message(
    amend: Callable[..., str],
    declare: Callable[..., dict[str, Any]],
    message: str,
    arguments: str,
    expected: str,
) -> None:
    declare("6.18")
    said = amend(message, arguments)
    assert (expected in said, bool(said)) == (True, bool(expected))


@pytest.mark.parametrize(
    ("name", "expected"), [(MAIN, "no clause is declared for the change"), ("README.md", "")]
)
def test_an_amended_commit_needs_a_clause_when_the_one_it_replaces_changed_pysvsim(
    amend: Callable[..., str], name: str, expected: str
) -> None:
    said = amend(CITED, "--no-edit", name)
    assert (expected in said, bool(said)) == (True, bool(expected))


def test_an_amended_commit_declared_mechanical_is_held_to_it_whole(
    amend: Callable[..., str], declare: Callable[..., dict[str, Any]]
) -> None:
    declare(reason="format it")
    assert f"{MAIN}: the code itself changes" in amend("Format it\n\nNo clause: format it", "")


def test_a_source_file_is_deleted_under_a_declared_clause(
    commit: Callable[..., str], declare: Callable[..., dict[str, Any]]
) -> None:
    declare("6.18")
    assert commit({"src/spare.py": None}, CITED) == ""


@pytest.mark.parametrize(
    ("command", "refused"),
    [
        ("git rm README.md; git commit -m a", True),
        ("git commit -m a; git rm README.md", False),
        ("for i in 1 2; do git commit -m a; git rm README.md; done", True),
        ("while ls; do git commit -m a; git rm README.md; done", True),
        ("bash -c 'until ls; do git commit -m a; git rm README.md; done'", True),
        ("f() { git commit -m a; }; git rm README.md; f", True),
        ("function f { git commit -m a; }; git rm README.md; f", True),
        ("f () { git commit -m a; }; git rm README.md; f", True),
        ("bash <<'EOF'\nfor i in 1 2; do git commit -m a; git rm README.md; done\nEOF", True),
        ("git commit -m 'for a'; cat > a <<'EOF'\nfor i in 1; do ls; done\nEOF\ngit rm b", False),
        ("for i in 1 2; do bash -c 'git commit -m a; git rm README.md'; done", True),
        ("f() { bash -c 'git commit -m a'; }; git rm README.md; f", True),
        ("bash -c 'git commit -m a; git rm README.md'; for i in 1 2; do ls; done", False),
        ("for i in 1 2; do git commit -m a; git status; done", False),
    ],
)
def test_a_commit_is_refused_when_another_git_command_may_stage_for_it(
    reasons: Callable[..., str], command: str, refused: bool
) -> None:
    assert ("what git rm leaves staged" in reasons(command)) is refused


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("git cherry-pick main", "git cherry-pick would make a commit unjudged"),
        ("bash -c 'git merge main'", "git merge would make a commit unjudged"),
        ("git rebase --exec 'git revert HEAD' main", "git revert would make a commit unjudged"),
        ("git rebase --exec 'git commit --amend' main", "what git rebase leaves staged"),
        ("git rebase main", ""),
    ],
)
def test_a_commit_that_git_commit_does_not_make_is_refused(
    reasons: Callable[..., str], command: str, expected: str
) -> None:
    said = reasons(command)
    assert (expected in said, bool(said)) == (True, bool(expected))


@pytest.mark.parametrize(("name", "refused"), [("README.md", False), (MAIN, True)])
def test_a_commit_applied_without_a_new_one_is_held_for_the_source_files_it_changes(
    reasons: Callable[..., str], repository: Path, git: Callable[..., str], name: str, refused: bool
) -> None:
    (repository / name).write_text("Changed.\n")
    git(repository, "commit", "--quiet", "--all", "--message", "Change")
    assert ("changes pysvsim" in reasons("git cherry-pick --no-commit HEAD")) is refused


def test_a_commit_is_checked_from_the_folder_claude_code_names(
    reasons: Callable[..., str], repository: Path
) -> None:
    (repository / MAIN).write_text("VALUE = 1\n")
    assert "no clause is declared for the change" in reasons(
        "git commit -m a main.py", cwd=str(repository / "src")
    )


def test_a_file_the_command_changes_before_its_commit_takes_it_in_is_checked(
    reasons: Callable[..., str], declare: Callable[..., dict[str, Any]]
) -> None:
    declare("6.18")
    assert "does not cite the declared §6.18" in reasons(
        f"sed -i '' s/0/1/ {MAIN} && git commit -am a"
    )


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("git commit -m a $F", "which files ${F} names in git commit"),
        ('git commit -m a -- "$F"', "which files ${F} names in git commit"),
        ("git add $F && git commit -m a", "which files ${F} names in git add"),
        ("git add $(ls) && git commit -m a", "which files $() names in git add"),
        ("cd $D && git commit -m a main.py", "which folder git commit runs in"),
        ("ls | xargs git add && git commit -m a", "which files xargs names in git add"),
        ("$G commit -m a", "which files ${G} names in git commit"),
        ("git $C -m a", "what git ${C} does"),
        ("su me -c 'git commit -m a'", "which files the text that names git commit stages"),
        ("git commit -m a --pathspec-from-file=names", "which files git commit --pathspec-from-"),
        ("git add 'a && git commit -m 'b c'", "where the words of this command end, as a single"),
    ],
)
def test_a_commit_whose_files_the_hook_cannot_tell_is_refused(
    reasons: Callable[..., str], command: str, expected: str
) -> None:
    assert reasons(command).startswith(f"The hook cannot tell {expected}")


def test_an_add_without_a_commit_may_name_its_files_in_any_way(reasons: Callable[..., str]) -> None:
    assert reasons("git add $F") == ""


@pytest.mark.parametrize(
    ("message", "expected"),
    [("Change it as §6.18 has it", ""), ("Change it", "does not cite the declared §6.18")],
)
def test_a_commit_of_every_change_is_held_to_its_message(
    reasons: Callable[..., str], repository: Path, declare: Callable[..., dict[str, Any]],
    message: str, expected: str,
) -> None:
    declare("6.18")
    (repository / MAIN).write_text("VALUE = 1\n")
    said = reasons(f"git commit -am '{message}'")
    assert (expected in said, bool(said)) == (True, bool(expected))


def test_every_commit_of_a_command_has_its_message_checked(
    commit: Callable[..., str], declare: Callable[..., dict[str, Any]]
) -> None:
    declare("6.18")
    command = "git commit -m 'Under §6.18' && git commit --allow-empty -F - <<'EOF'\n{}\nEOF"
    said = commit({MAIN: "VALUE = 1\n"}, "§6.18: a name is declared.", command)
    assert "opens a line with a clause as its label" in said


@pytest.mark.parametrize(
    ("command", "refused"),
    [
        ("git commit -F message.txt", True),
        ("S=.; git commit -F $S/message.txt", True),
        ("git commit -F - < message.txt", True),
        ("echo 'Change it' > message.txt && git commit -F message.txt", False),
        ("git commit -m 'Change it' --trailer 'Note=§99.9'", True),
        ("git commit -m 'Change it' --trailer 'Note=§6.18'", False),
    ],
)
def test_a_commit_is_judged_by_the_message_it_will_have(
    commit: Callable[..., str],
    declare: Callable[..., dict[str, Any]],
    command: str,
    refused: bool,
) -> None:
    declare("6.18")
    files: dict[str, str | None] = {"message.txt": "Under §99.9.\n", MAIN: "VALUE = 1\n"}
    assert ("cites §99.9" in commit(files, "", command)) is refused


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("git commit -F message.txt", ""),
        ("S=.; git commit -F $S/message.txt", ""),
        ("echo x > message.txt; git commit -F message.txt", "its message could not be read"),
        ("git commit -F $S/message.txt", "its message could not be read"),
    ],
)
def test_a_commit_of_pysvsim_needs_a_message_the_hook_can_read(
    commit: Callable[..., str],
    declare: Callable[..., dict[str, Any]],
    command: str,
    expected: str,
) -> None:
    declare("6.18")
    said = commit({"message.txt": CITED, MAIN: "VALUE = 1\n"}, "", command)
    assert (expected in said, bool(said)) == (True, bool(expected))


def test_a_mechanical_commit_needs_only_its_reason(
    commit: Callable[..., str], declare: Callable[..., dict[str, Any]]
) -> None:
    declare(reason="format it")
    assert (
        commit(
            {"src/spare.py": "SPARE = 1  # the least\n"},
            "Format it\n\nNo clause: format it",
        )
        == ""
    )


@pytest.mark.parametrize(
    ("files", "message", "expected"),
    [
        (
            {"src/spare.py": "SPARE = 1  # the least\n"},
            "Format it",
            "does not carry the line 'No clause: format it'",
        ),
        (
            {"src/spare.py": "SPARE = 2\n"},
            "a\n\nNo clause: format it",
            "src/spare.py: the code itself changes. Declare",
        ),
        (
            {f"src/new{n}.py": "A = 1\n" for n in range(8)},
            "a\n\nNo clause: format it",
            "src/new5.py: the code itself changes; and 2 more",
        ),
    ],
)
def test_a_commit_declared_mechanical_is_held_to_it(
    commit: Callable[..., str],
    declare: Callable[..., dict[str, Any]],
    files: dict[str, Any],
    message: str,
    expected: str,
) -> None:
    declare(reason="format it")
    assert expected in commit(files, message)


@pytest.mark.parametrize(
    "command",
    [
        f"git add {MAIN} && git commit -m 'No clause: format it'",
        "git commit -am 'No clause: format it'",
        f"git commit -m 'No clause: format it' {MAIN}",
    ],
)
def test_a_mechanical_commit_is_staged_first(
    reasons: Callable[..., str], repository: Path, declare: Callable[..., dict[str, Any]],
    command: str,
) -> None:
    declare(reason="format it")
    (repository / MAIN).write_text("VALUE = 0  # none\n")
    assert f"The commit adds {MAIN} as it runs" in reasons(command)


@pytest.mark.parametrize("form", FORMS)
def test_a_commit_is_checked_wherever_it_stands_in_a_command(
    reasons: Callable[..., str], repository: Path, git: Callable[..., str], form: str
) -> None:
    (repository / MAIN).write_text("VALUE = 1\n")
    git(repository, "add", MAIN)
    assert "no clause is declared for the change" in reasons(form.format("commit -m a"))


@pytest.mark.parametrize("form", HANDED)
def test_a_commit_the_hook_cannot_follow_is_refused(reasons: Callable[..., str], form: str) -> None:
    assert "The hook cannot tell wh" in reasons(form.format("commit -m a"))


@pytest.mark.parametrize(
    "command",
    [
        "grep -n 'a\\|git commit' README.md",
        "LC_ALL=C /usr/bin/grep 'a\\|git push' README.md",
        "echo 'done; git commit -m a'",
        "git log --grep='a; git push'",
        "gh issue close 5 --comment 'It ran `git commit`'",
        "for word in git commit; do ls; done",
        "bash scripts/tool.sh",
    ],
)
def test_a_text_that_only_names_a_commit_is_none(
    committed: Callable[[str, str, str], None],
    reasons: Callable[..., str],
    repository: Path,
    git: Callable[..., str],
    command: str,
) -> None:
    committed("README.md", "Changed.\n", "Change it")
    (repository / MAIN).write_text("VALUE = 1\n")
    git(repository, "add", MAIN)
    assert reasons(command) == ""


def test_git_failing_is_an_error_and_not_an_empty_answer(
    reasons: Callable[..., str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", os.path.dirname(tmp_path))
    with pytest.raises(rules.GitFailed):
        reasons("git commit -m a")


def test_the_first_issue_command_is_shown_the_rules_for_claims_about_a_standard(
    bash: Callable[..., dict[str, Any]],
) -> None:
    told = [
        bash(command).get("additionalContext")
        for command in ("gh issue view 5", "gh issue view 6", "gh issue close 5")
    ]
    assert told == [rules.LRM_RULES, None, None]


@pytest.mark.parametrize(
    ("command", "shown"),
    [
        ("new() { gh issue create --title a; }; new", True),
        ("GH_PAGER=cat gh issue view 5", True),
        ("env A=1 gh issue view 5", True),
        ("if gh issue view 5; then ls; fi", True),
        ("gh -R a/b issue view 5", True),
        ("gh --repo=a/b issue view 5", True),
        ("/opt/homebrew/bin/gh issue view 5", True),
        ("gh issue list", False),
        ("gh pr view 5", False),
        ("grep 'a\\|gh issue view' README.md", False),
    ],
)
def test_an_issue_command_is_known_wherever_it_stands_in_a_command(
    bash: Callable[..., dict[str, Any]], command: str, shown: bool
) -> None:
    assert (rules.LRM_RULES in bash(command).get("additionalContext", "")) is shown


@pytest.mark.parametrize(
    ("command", "found"),
    [
        (f"rm {MAIN}", f"this is a change to {MAIN}."),
        ("git commit --allow-empty -m a", "this is a commit."),
        ("git cherry-pick main", "a commit."),
        ("git commit -m 'a", "this is a commit."),
        (f"rm {MAIN}; git commit -am a", f"this is a change to {MAIN} and a commit."),
    ],
)
def test_an_agent_changes_no_source_file_and_commits_nothing(
    reasons: Callable[..., str], declare: Callable[..., dict[str, Any]], command: str, found: str
) -> None:
    declare("6.18")
    assert found in reasons(command, agent_id="a1")


@pytest.mark.parametrize(
    "command",
    [f"cat {MAIN}", "rm README.md", "git -C /elsewhere commit -m a", "ls 'a", "gh issue view 5"],
)
def test_an_agent_may_run_any_other_command(
    bash: Callable[..., dict[str, Any]], command: str
) -> None:
    assert bash(command, agent_id="a1") == {}
