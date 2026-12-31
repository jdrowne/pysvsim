import ast

import pytest

import design_tests

PATH = "test/unit/test_main.py"
RETURNS = f"{PATH}::test_returns"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (f"// Shown by {RETURNS}\nmodule top; endmodule\n", [(RETURNS, "")]),
        (
            f"// Shown by {RETURNS}\n// Shown by test/test_a.py::TestB::test_c\n",
            [(RETURNS, ""), ("test/test_a.py::TestB::test_c", "")],
        ),
        (f"// Shown by {RETURNS}, left to #70\n", [(RETURNS, "70")]),
        (f"// Shown by {PATH}\n", []),
        (f"// Shown by {RETURNS}[7]\n", []),
        ("// Shown by src/test_main.py::test_returns\n", []),
        (f"// Shown by {RETURNS}, some day\n", []),
        (f"module top; endmodule // Shown by {RETURNS}\n", []),
    ],
)
def test_a_design_names_each_of_its_tests_in_a_line_of_its_own(
    text: str, expected: list[tuple[str, str]]
) -> None:
    assert design_tests.MARK.findall(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("def test_a(): pass", {"p::test_a": False}),
        ("async def test_a(): pass", {"p::test_a": False}),
        ("class TestB:\n    def test_a(self): pass", {"p::TestB::test_a": False}),
        ("@pytest.mark.xfail\ndef test_a(): pass", {"p::test_a": True}),
        ("@pytest.mark.xfail(strict=True)\ndef test_a(): pass", {"p::test_a": True}),
        ("@pytest.mark.skip(reason='b')\ndef test_a(): pass", {"p::test_a": True}),
        ("@pytest.mark.skipif(B, reason='b')\ndef test_a(): pass", {"p::test_a": True}),
        ("def test_a():\n    pytest.xfail('b')", {"p::test_a": True}),
        ("def test_a():\n    if B:\n        pytest.skip('b')", {"p::test_a": True}),
        ("def test_a(b):\n    b.skip()", {"p::test_a": False}),
        ("@pytest.mark.parametrize('b', [1])\ndef test_a(b): pass", {"p::test_a": False}),
        (
            "@pytest.mark.parametrize('b', [pytest.param(1, marks=pytest.mark.xfail)])\n"
            "def test_a(b): pass",
            {"p::test_a": True},
        ),
        (
            "@pytest.mark.xfail\nclass TestB:\n    def test_a(self): pass\ndef test_c(): pass",
            {"p::TestB::test_a": True, "p::test_c": False},
        ),
        (
            "class TestB:\n    pytestmark = pytest.mark.skip\n    def test_a(self): pass",
            {"p::TestB::test_a": True},
        ),
        ("def test_a(): pass\npytestmark = [pytest.mark.xfail]", {"p::test_a": True}),
        ("LATER = pytest.mark.xfail\ndef test_a(): pass", {"p::test_a": False}),
    ],
)
def test_a_test_is_read_with_whether_it_is_held_back(
    text: str, expected: dict[str, bool]
) -> None:
    assert dict(design_tests.tests_in(ast.parse(text).body, "p", False)) == expected


@pytest.mark.parametrize(
    ("count", "expected"), [(1, "a0"), (12, "a11"), (13, "a11 and 1 more")]
)
def test_a_long_list_of_designs_is_cut(count: int, expected: str) -> None:
    told = design_tests.told_short([f"a{number}" for number in range(count)])
    assert told.split(", ")[-1] == expected
