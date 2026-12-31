import pytest

import mechanical

FUNCTION = "def f(a):\n    return a\n"


@pytest.mark.parametrize(("before", "after"), [
    (FUNCTION, "def f( a ):\n\n    return (a)\n"),
    (FUNCTION, "def f(a):\n    return a  # why\n"),
    (FUNCTION, 'def f(a):\n    """Say what it does."""\n    return a\n'),
    ('"""One."""\nA = 1\n', '"""Two."""\nA = 1\n'),
    ("import a\nimport b\n\nA = 1\n", "import b\nimport a\n\nA = 1\n"),
    ("from a import b, c\n", "from a import c\nfrom a import b\n"),
    ("", ""),
    ("", '"""A package."""\n'),
    ("# Nothing yet\n", ""),
])
def test_a_difference_that_leaves_the_code_alone_is_mechanical(before: str, after: str) -> None:
    assert not mechanical.difference_problems("src/a.py", before, after)


@pytest.mark.parametrize(("before", "after"), [
    (FUNCTION, "def f(a):\n    return -a\n"),
    (FUNCTION, "def f(b):\n    return b\n"),
    (FUNCTION, ""),
    ("", FUNCTION),
    ("from a import b\n", "from c import b\n"),
    ("from a import b\n", "from .a import b\n"),
    ("from a import b\n", "from a import b as c\n"),
    ("import a\n", ""),
    ("A = 1\nimport a\n", "import a\nA = 1\n"),
    ('A = "x"\n', 'A = "y"\n'),
    ('A = 1\n"x"\n', 'A = 1\n"y"\n'),
])
def test_a_difference_in_the_code_is_not_mechanical(before: str, after: str) -> None:
    assert mechanical.difference_problems("src/a.py", before, after) == [
        "src/a.py: the code itself changes"
    ]


def test_a_file_python_cannot_read_is_not_mechanical() -> None:
    assert mechanical.difference_problems("src/a.py", "A = 1\n", "A = (\n")[0].startswith(
        "src/a.py: it cannot be read as Python: "
    )


@pytest.mark.parametrize(("after", "expected"), [
    ("a  b\n", []),
    ("a c\n", ["test/a.sv: only Python files can change mechanically"]),
])
def test_any_other_file_changes_mechanically_in_its_whitespace_alone(
    after: str, expected: list[str]
) -> None:
    assert mechanical.difference_problems("test/a.sv", "a b\n", after) == expected
