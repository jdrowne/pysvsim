import json
import subprocess
import time
from pathlib import Path
from typing import Any

ASKING_SECONDS = 6
DELAYS = (1, 2)
Answer = dict[str, Any]


class Unanswered(RuntimeError):
    pass


def ask(root: Path, asked: str) -> Answer:
    query = (
        "query($owner: String!, $name: String!)"
        f" {{ repository(owner: $owner, name: $name) {{ {asked} }} }}"
    )
    done = subprocess.run(
        [
            "gh", "api", "graphql",
            "-F", "owner={owner}", "-F", "name={repo}", "-f", f"query={query}",
        ],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
        timeout=ASKING_SECONDS,
    )
    told = json.loads(done.stdout) if done.stdout.strip() else {}
    found: Answer | None = (told.get("data") or {}).get("repository")
    unknown = all(error.get("type") == "NOT_FOUND" for error in told.get("errors", []))
    if found is None or not unknown:
        raise ValueError(f"gh exited with status {done.returncode}: {done.stderr.strip()[:300]}")
    return found


def told_of(root: Path, asked: str) -> Answer:
    delays = iter(DELAYS)
    while True:
        try:
            return ask(root, asked)
        except (OSError, subprocess.TimeoutExpired, ValueError) as error:
            delay = next(delays, None)
            if delay is None:
                raise Unanswered(
                    "GitHub did not say what the issues named in the designs hold"
                    f" ({len(DELAYS) + 1} tries, the last ending in {type(error).__name__}:"
                    f" {error}), so this push waits. Try again once gh answers."
                ) from error
        time.sleep(delay)
