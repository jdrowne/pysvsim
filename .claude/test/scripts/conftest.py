import os
import runpy
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))


@pytest.fixture()
def run_script(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> Callable[..., SimpleNamespace]:
    def run(name: str, *arguments: str) -> SimpleNamespace:
        monkeypatch.setattr(sys, "argv", [name, *arguments])
        with pytest.raises(SystemExit) as stop:
            runpy.run_path(str(SCRIPTS / name), run_name="__main__")
        printed = capsys.readouterr()
        return SimpleNamespace(code=stop.value.code, out=printed.out.splitlines(), err=printed.err)

    return run


@pytest.fixture()
def start() -> Callable[..., SimpleNamespace]:
    def run(name: str, *arguments: str, **environment: str) -> SimpleNamespace:
        done = subprocess.run(
            [sys.executable, str(SCRIPTS / name), *arguments],
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, **environment},
        )
        return SimpleNamespace(code=done.returncode, out=done.stdout.splitlines(), err=done.stderr)

    return run


@pytest.fixture()
def program(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[[str, str], Path]:
    folder = tmp_path / "programs"
    folder.mkdir()
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")

    def write(name: str, script: str) -> Path:
        path = folder / name
        path.write_text(f"#!{sys.executable}\nimport json\nimport os\nimport sys\n{script}\n")
        path.chmod(0o755)
        return path

    return write
