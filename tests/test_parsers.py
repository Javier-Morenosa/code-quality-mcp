"""Tests for output parsers."""

from code_quality_mcp.parsers import (
    parse_complexity,
    parse_flake8,
    parse_mypy,
    parse_vulture,
)


FLAKE8_OUTPUT = """\
src/foo.py:10:1: E302 expected 2 blank lines, found 1
src/foo.py:25:80: E501 line too long (120 > 79 characters)
src/bar.py:3:5: F401 'os' imported but unused
"""

MYPY_OUTPUT = """\
src/foo.py:10: error: Function is missing a return type annotation
src/bar.py:5: error: Argument 1 to "open" has incompatible type "int"; expected "str | bytes | PathLike[str] | PathLike[bytes] | int"
src/bar.py:12: note: See https://mypy.rtfd.io/en/stable/_refs.html#code-arg-type
"""

COMPLEXITY_OUTPUT = """\
src/foo.py:42:1: C901 'complex_func' is too complex (12)
src/bar.py:10:1: C901 'another_func' is too complex (15)
"""

VULTURE_OUTPUT = """\
src/foo.py:7: unused variable 'x' (80% confidence)
src/bar.py:20: unused function 'helper' (100% confidence)
"""


def test_parse_flake8() -> None:
    issues = parse_flake8(FLAKE8_OUTPUT)
    assert len(issues) == 3
    assert issues[0].code == "E302"
    assert issues[0].line == 10
    assert issues[2].code == "F401"


def test_parse_mypy() -> None:
    issues = parse_mypy(MYPY_OUTPUT)
    assert len(issues) == 3
    assert issues[0].level == "error"
    assert issues[2].level == "note"


def test_parse_complexity() -> None:
    issues = parse_complexity(COMPLEXITY_OUTPUT)
    assert len(issues) == 2
    assert all(i.code.startswith("C") for i in issues)


def test_parse_vulture() -> None:
    items = parse_vulture(VULTURE_OUTPUT)
    assert len(items) == 2
    assert items[0].confidence == 80
    assert items[1].confidence == 100
