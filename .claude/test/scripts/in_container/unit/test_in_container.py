import os

import in_container


def test_the_image_is_made_with_the_newest_python() -> None:
    assert in_container.build() == [
        "docker", "build", "--quiet", "--pull", "--tag", "pysvsim-tools",
        f"{in_container.REPO}/.claude/scripts/container",
    ]


def test_a_command_sees_the_repository_and_cannot_change_it() -> None:
    assert in_container.run(["pytest", "-n", "8"]) == [
        "docker", "run", "--rm", "--init", "--user", f"{os.getuid()}:{os.getgid()}",
        "--volume", f"{in_container.REPO}:/mnt/pysvsim:ro", "pysvsim-tools", "pytest", "-n", "8",
    ]
