import re
import shlex
from collections.abc import Iterable
from pathlib import Path

import citations
import rules

MAIN = "main"
REDIRECTED = re.compile(r"\s\d*[<>].*")
EVERY_BRANCH = {"--all", "--branches", "--mirror"}
VALUED = {"-o", "--push-option", "--receive-pack", "--exec", "--repo"}


def positional(words: Iterable[str]) -> list[str]:
    found = []
    stream = iter(words)
    for word in stream:
        if word in VALUED:
            next(stream, None)
        elif not word.startswith("-"):
            found.append(word)
    return found


def sent_by_default(root: Path, branch: str) -> bool:
    place = f"refs/heads/{branch}"
    target = rules.git(root, "for-each-ref", "--format=%(push:short)", place).strip()
    return MAIN in (branch, target.partition("/")[2])


def tips(root: Path, arguments: str) -> list[str]:
    try:
        words = shlex.split(REDIRECTED.sub("", arguments))
    except ValueError:
        return ["HEAD"]
    if EVERY_BRANCH & set(words):
        return [MAIN]
    branch = rules.git(root, "branch", "--show-current").strip()
    refspecs = positional(words)[1:]
    if not refspecs:
        return ["HEAD"] if "--tags" not in words and sent_by_default(root, branch) else []
    found = []
    for refspec in refspecs:
        source, colon, target = refspec.removeprefix("+").partition(":")
        target = (target if colon else source).removeprefix("refs/heads/")
        if "$" in refspec or "`" in refspec:
            found.append("HEAD")
        elif "*" in target or not source and not target:
            found.append(MAIN)
        elif target == MAIN or target == "HEAD" and branch == MAIN:
            found.append(source or "HEAD")
    return found


def every_tip(root: Path, commands: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(tip for arguments in commands for tip in tips(root, arguments)))


def changes_pysvsim(root: Path, sent: Iterable[str]) -> bool:
    asked = ("--name-only", "--no-renames")
    return any(
        path.startswith(citations.CHANGE_SCOPE)
        for tip in sent
        for path in rules.git_names(root, "diff", *asked, f"origin/{MAIN}...{tip}", "--")
    )
