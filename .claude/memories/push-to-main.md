---
name: push-to-main
description: Commit straight to main and push a finished change without asking; no pull requests, and no branch but main ever goes to the remote.
metadata:
  type: feedback
---

# Push to main

Commit to `main` and push finished work without asking first. Do not create
feature branches, and do not suggest a pull request.

**Why:** `main` is meant to be the only branch on the remote, and this
repository does not use pull requests.

**How to apply:** Asking for a change to the repository is also asking for it to
be committed and pushed once it is done. Break larger work into ordered commits,
not branches. Never push another branch, not even a short-lived backup. A
question, or a request to look into something, is not a request for a change. A
force push or a rewrite of pushed history is still asked about first.
