---
name: explanations-are-plain
description: Reports and questions to the user are in everyday words, without internal names or tool jargon
metadata:
  type: feedback
---

# Explanations are plain

Write to the user in everyday words: what was done, whether it works, and what
they need to decide. Leave out file names, settings and tool internals unless
they ask, and explain a technical term in the sentence that first needs it.

**Why:** on 2026-12-31 the user could not follow an account of why some tests
failed, and had to ask twice what was being offered.

**How to apply:** a question to the user says what happens with a yes and with a
no. Read the message as someone who has not seen the code before sending it. A
summary keeps the user's own words out as well:
[[user-words-are-never-recorded-verbatim]].
