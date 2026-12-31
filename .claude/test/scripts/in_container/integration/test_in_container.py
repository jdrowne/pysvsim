from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

import pytest

import in_container


@pytest.mark.parametrize("arguments", [(), ("--help",), ("-n", "8")])
def test_a_call_without_a_command_is_told_how_to_give_one(
    run_script: Callable[..., SimpleNamespace], arguments: tuple[str, ...]
) -> None:
    assert run_script("in_container.py", *arguments).code == in_container.USAGE


def test_nothing_runs_when_the_image_cannot_be_made(
    run_script: Callable[..., SimpleNamespace], program: Callable[[str, str], Path]
) -> None:
    program("docker", "sys.exit(sys.argv[1] == 'build')")
    assert run_script("in_container.py", "pytest").code == (
        "The image pysvsim-tools could not be made. Is Docker Desktop running?"
    )


@pytest.mark.parametrize("code", [0, 3])
def test_a_command_ends_as_it_ends_in_the_container(
    run_script: Callable[..., SimpleNamespace], program: Callable[[str, str], Path], code: int
) -> None:
    program("docker", f"sys.exit({code} if sys.argv[1] == 'run' else 0)")
    assert run_script("in_container.py", "pytest").code == code
