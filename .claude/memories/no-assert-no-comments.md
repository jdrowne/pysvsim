---
name: no-assert-no-comments
description: No workflow in pysvsim runs assert-no-comments, neither as a job nor as a tool
metadata:
  type: feedback
---

# No assert-no-comments

Keep `assert-no-comments` out of every file in `.github/workflows/`. The user
ruled it out for all of them on 2026-12-31, after it had come along with
workflows copied from deltahdl. The other `assert-*` checks stay.

**Why:** the user gave no reason. They had already taken the job out of
`release.yml` before the copies brought it back.

**How to apply:** when copying a workflow from deltahdl, whose own workflows
still have the job, delete it from the copy. Commit and push as in
[[push-to-main]].
