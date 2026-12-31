from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace


def test_only_what_the_command_prints_is_shown(
    start: Callable[..., SimpleNamespace], program: Callable[[str, str], Path]
) -> None:
    program("docker", "print(sys.argv[1], *sys.argv[-2:])")
    assert start("in_container.py", "pytest", "test").out == ["run pytest test"]
