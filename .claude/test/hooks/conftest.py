import importlib
import io
import json
import os
import runpy
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

CLAUDE = Path(__file__).resolve().parents[2]
HOOKS = CLAUDE / "hooks"
sys.path[:0] = [str(HOOKS), str(CLAUDE / "scripts")]

MAIN_TEXT = "VALUE = 0\n"
SESSION = "a-session"


@pytest.fixture(name="scratch")
def fixture_scratch(tmp_path: Path) -> Path:
    folder = tmp_path / "scratch"
    folder.mkdir()
    return folder


@pytest.fixture(name="run_hook")
def fixture_run_hook(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> Callable[..., str]:
    def run(name: str, event: dict[str, Any], *arguments: str) -> str:
        monkeypatch.setattr(sys, "argv", [name, *arguments])
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"session_id": SESSION, **event})))
        runpy.run_path(str(HOOKS / name), run_name="__main__")
        return capsys.readouterr().out

    return run


@pytest.fixture()
def exit_code(run_hook: Callable[..., str]) -> Callable[..., Any]:
    def run(name: str, *arguments: str) -> Any:
        try:
            run_hook(name, {}, *arguments)
        except SystemExit as stop:
            return stop.code
        return None

    return run


@pytest.fixture(name="answer")
def fixture_answer(run_hook: Callable[..., str]) -> Callable[..., dict[str, Any]]:
    def run(name: str, event: dict[str, Any], *arguments: str) -> dict[str, Any]:
        printed = run_hook(name, event, *arguments)
        return json.loads(printed)["hookSpecificOutput"] if printed.strip() else {}

    return run


@pytest.fixture(name="git")
def fixture_git(monkeypatch: pytest.MonkeyPatch) -> Callable[..., str]:
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)

    def run(folder: Path, *arguments: str) -> str:
        return subprocess.run(
            ["git", "-C", str(folder), *arguments], capture_output=True, text=True, check=True
        ).stdout

    return run


@pytest.fixture(name="repository")
def fixture_repository(
    tmp_path: Path,
    git: Callable[..., str],
    monkeypatch: pytest.MonkeyPatch,
) -> Path:
    origin, root = tmp_path / "origin.git", tmp_path / "repository"
    git(tmp_path, "init", "--quiet", "--bare", "--initial-branch=main", str(origin))
    git(tmp_path, "init", "--quiet", "--initial-branch=main", str(root))
    git(root, "config", "user.name", "A Tester")
    git(root, "config", "user.email", "tester@example.com")
    git(root, "remote", "add", "origin", str(origin))
    files = {
        "src/main.py": MAIN_TEXT,
        "src/spare.py": "SPARE = 1\n",
        "test/unit/test_main.py": "def test_main() -> None:\n    assert True\n",
        "scripts/tool.py": "VALUE = 1\n",
        "README.md": "A repository.\n",
    }
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    git(root, "add", "--all")
    git(root, "commit", "--quiet", "--message", "Start")
    git(root, "push", "--quiet", "--set-upstream", "origin", "main")
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(root))
    return root


@pytest.fixture
def other_case(tmp_path: Path) -> Path:
    root = tmp_path / "work"
    for folder in ("src", "test", "lib", "docs"):
        (root / folder).mkdir(parents=True)
    name_too(root / "SRC", root / "src")
    name_too(tmp_path / "WORK", root)
    return root


def name_too(other: Path, plain: Path) -> None:
    if not other.exists():
        other.symlink_to(plain)


@pytest.fixture
def other_source(repository: Path) -> str:
    if not (repository / "SRC").exists():
        (repository / ".git/info/exclude").write_text("SRC\n")
        name_too(repository / "SRC", repository / "src")
    return "SRC/main.py"


@pytest.fixture(name="bash")
def fixture_bash(
    answer: Callable[..., dict[str, Any]], repository: Path, scratch: Path
) -> Callable[..., dict[str, Any]]:
    def run(command: str, **more: Any) -> dict[str, Any]:
        event = {
            "tool_name": "Bash",
            "cwd": str(repository),
            "scratchpad_dir": str(scratch),
            "tool_input": {"command": command},
        }
        return answer("guard_bash.py", {**event, **more})

    return run


@pytest.fixture()
def reasons(bash: Callable[..., dict[str, Any]]) -> Callable[..., str]:
    def run(command: str, **more: Any) -> str:
        return str(bash(command, **more).get("permissionDecisionReason", ""))

    return run


@pytest.fixture()
def program(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[[str, str], Path]:
    folder = tmp_path / "programs"
    folder.mkdir()
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")

    def write(name: str, script: str) -> Path:
        path = folder / name
        path.write_text(f"#!{sys.executable}\nimport json\nimport sys\n{script}\n")
        path.chmod(0o755)
        return path

    return write


@pytest.fixture(name="clauses")
def fixture_clauses(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[[str], Path]:
    cache = tmp_path / "cache"
    cache.mkdir()
    lrm = importlib.import_module("lrm")
    for module in (importlib.import_module("citations"), lrm):
        monkeypatch.setattr(module, "CACHE", cache)
    index_path: Callable[[str], Path] = lrm.index_path
    index_path("1800-2023").write_text(
        json.dumps({"6.18": 1, "11.4.14": 2, "26.3": 3, "A.10": 4})
    )
    index_path("1800.2-2020").write_text(json.dumps({"5.3": 1}))
    return index_path


@pytest.fixture()
def declare(scratch: Path, clauses: Callable[[str], Path]) -> Callable[..., dict[str, Any]]:
    citations = importlib.import_module("citations")
    known = json.loads(clauses("1800-2023").read_text())
    event = {"scratchpad_dir": str(scratch)}

    def record(*names: str, reason: str | None = None) -> dict[str, Any]:
        if not known.keys() >= set(names):
            raise ValueError(f"the made-up index does not hold every one of {names}")
        stamps = scratch / "hook_stamps"
        stamps.mkdir(parents=True, exist_ok=True)
        with (stamps / citations.LEDGER).open("a") as ledger:
            ledger.writelines(f"1800-2023 {name} 1 1\n" for name in names)
        work = {"none": reason} if reason else [["1800-2023", name] for name in names]
        (stamps / citations.WORK).write_text(json.dumps(work))
        return event

    return record
