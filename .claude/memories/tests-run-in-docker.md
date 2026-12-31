---
name: tests-run-in-docker
description: Tests, linters and the other checks run in a container under Docker Desktop through in_container.py, never directly on the Mac
metadata:
  type: feedback
---

# Tests run in Docker

Run every local test, linter or other check with
`python3 .claude/scripts/in_container.py <command>`. A tool that is missing goes
into `.claude/scripts/container/Dockerfile`, never onto the Mac and not into a
virtual environment there either.

**Why:** on 2026-12-31 the user objected to tests being run on the Mac itself
and wants pysvsim to work as deltahdl does, where such tools were taken off the
Mac and run in Docker Desktop.

**How to apply:** the container works on a throwaway copy of the working tree,
so uncommitted changes are tested and nothing it writes comes back. The hooks
are the exception: Claude Code starts them on the Mac, so Python stays there.
