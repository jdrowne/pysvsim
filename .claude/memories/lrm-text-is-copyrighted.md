---
name: lrm-text-is-copyrighted
description: The SystemVerilog LRM (IEEE 1800) is copyrighted, so nothing written here quotes it; cite the clause number and paraphrase the rule.
metadata:
  type: feedback
---

# The LRM is paraphrased, never quoted

Do not put the text of the SystemVerilog LRM (IEEE 1800) verbatim anywhere: not
in code, a comment, a docstring, a test, a diagnostic, a document, an issue, a
commit message or a memory. Cite the clause by number and state its rule in
fresh words.

**Why:** The LRM's text is IEEE's copyright, and this repository is public, so
quoting its sentences here would redistribute them. A paraphrase carries the
rule without the text.

**How to apply:** Write `§4.7 leaves a simulator free to choose which active
event it runs next`, not the clause's own sentence in quotation marks. Changing
a word or two of the original is still copying; restate the rule from scratch.
The same goes for the LRM's tables, figures and code examples: write new ones. A
name the standard defines, such as a keyword, a system task or an event region,
is not a quotation and is used as is.
