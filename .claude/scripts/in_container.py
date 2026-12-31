import os
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

USAGE = """Run a test or a check of pysvsim in a container under Docker Desktop.

python3 .claude/scripts/in_container.py COMMAND [ARG ...]

For example:

python3 .claude/scripts/in_container.py pytest -n 8 --import-mode=importlib .claude/test
python3 .claude/scripts/in_container.py bash -c 'MYPYPATH=src mypy --strict src/'

The image holds the newest Python and every tool the workflows install. It is made from
.claude/scripts/container/Dockerfile, and made again when that file, the newest Python or the
newest Node changes. A tool that is missing goes into that file and not onto the machine.

The command starts in the top folder of a copy of the repository as it is now, with the changes
that are not committed. It runs as the user who starts it and sees nothing else of the machine.
The repository itself cannot be changed from there, and what the command writes is gone when it
ends.
"""

REPO = Path(__file__).resolve().parents[2]
CONTAINER = Path(__file__).resolve().parent / "container"
IMAGE = "pysvsim-tools"


def build() -> list[str]:
    return ["docker", "build", "--quiet", "--pull", "--tag", IMAGE, str(CONTAINER)]


def run(command: Sequence[str]) -> list[str]:
    return ["docker", "run", "--rm", "--init", "--user", f"{os.getuid()}:{os.getgid()}",
            "--volume", f"{REPO}:/mnt/pysvsim:ro", IMAGE, *command]


def main() -> None:
    command = sys.argv[1:]
    if not command or command[0].startswith("-"):
        sys.exit(USAGE)
    if subprocess.run(build(), stdout=subprocess.DEVNULL, check=False).returncode:
        sys.exit(f"The image {IMAGE} could not be made. Is Docker Desktop running?")
    sys.exit(subprocess.run(run(command), check=False).returncode)


if __name__ == "__main__":
    main()
