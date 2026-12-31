import ast
from collections.abc import Iterable, Sequence
from pathlib import Path

import citations
import rules

IMPORTS = (ast.Import, ast.ImportFrom)
DOCUMENTED = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)


def is_text(statement: ast.stmt) -> bool:
    return (
        isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Constant)
        and isinstance(statement.value.value, str)
    )


def undocumented(tree: ast.Module) -> ast.Module:
    for node in ast.walk(tree):
        if isinstance(node, DOCUMENTED) and node.body and is_text(node.body[0]):
            node.body = node.body[1:]
    return tree


def imported(statements: Iterable[ast.stmt]) -> list[str]:
    return sorted(
        f"{getattr(each, 'level', '')} {getattr(each, 'module', '')} {ast.dump(name)}"
        for each in statements
        if isinstance(each, IMPORTS)
        for name in each.names
    )


def leading_imports(statements: Sequence[ast.stmt]) -> int:
    return next(
        (at for at, each in enumerate(statements) if not isinstance(each, IMPORTS)),
        len(statements),
    )


def code_of(text: str) -> tuple[list[str], list[str]]:
    body = undocumented(ast.parse(text)).body
    start = leading_imports(body)
    return imported(body[:start]), [ast.dump(each) for each in body[start:]]


def difference_problems(path: str, before: str, after: str) -> list[str]:
    if not path.endswith(".py"):
        same = before.split() == after.split()
        return [] if same else [f"{path}: only Python files can change mechanically"]
    try:
        same = code_of(before) == code_of(after)
    except SyntaxError as error:
        return [f"{path}: it cannot be read as Python: {error}"]
    return [] if same else [f"{path}: the code itself changes"]


def staged_problems(root: Path, changes: Iterable[tuple[str, str, str]]) -> list[str]:
    found: list[str] = []
    for path, base, state in changes:
        if not path.startswith(citations.CHANGE_SCOPE):
            continue
        if state not in ("A", "D", "M"):
            found.append(f"{path}: the commit changes the type of the file")
            continue
        before = "" if state == "A" else rules.git(root, "show", f"{base}:{path}")
        after = "" if state == "D" else rules.git(root, "show", f":{path}")
        found += difference_problems(path, before, after)
    return found
