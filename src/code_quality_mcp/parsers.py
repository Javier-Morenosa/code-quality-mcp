"""Parse raw CLI output into structured summaries."""

from __future__ import annotations

import re
from dataclasses import dataclass, field


# ---------------------------------------------------------------------------
# Shared
# ---------------------------------------------------------------------------

@dataclass
class Issue:
    file: str
    line: int
    col: int
    code: str
    message: str

    def __str__(self) -> str:
        return f"{self.file}:{self.line}:{self.col}  {self.code}  {self.message}"


# ---------------------------------------------------------------------------
# flake8 (style + complexity)
# ---------------------------------------------------------------------------

_FLAKE8_RE = re.compile(
    r"^(?P<file>.+?):(?P<line>\d+):(?P<col>\d+):\s*(?P<code>[A-Z]\d+)\s+(?P<msg>.+)$"
)


def parse_flake8(output: str) -> list[Issue]:
    issues: list[Issue] = []
    for line in output.splitlines():
        m = _FLAKE8_RE.match(line.strip())
        if m:
            issues.append(
                Issue(
                    file=m["file"],
                    line=int(m["line"]),
                    col=int(m["col"]),
                    code=m["code"],
                    message=m["msg"],
                )
            )
    return issues


def parse_complexity(output: str) -> list[Issue]:
    """Filter flake8 output to C-prefixed (McCabe) warnings only."""
    return [i for i in parse_flake8(output) if i.code.startswith("C")]


# ---------------------------------------------------------------------------
# mypy
# ---------------------------------------------------------------------------

_MYPY_RE = re.compile(
    r"^(?P<file>.+?):(?P<line>\d+):\s*(?P<level>error|warning|note):\s*(?P<msg>.+)$"
)


@dataclass
class MypyIssue:
    file: str
    line: int
    level: str
    message: str

    def __str__(self) -> str:
        return f"{self.file}:{self.line}  [{self.level}]  {self.message}"


def parse_mypy(output: str) -> list[MypyIssue]:
    issues: list[MypyIssue] = []
    for line in output.splitlines():
        m = _MYPY_RE.match(line.strip())
        if m:
            issues.append(
                MypyIssue(
                    file=m["file"],
                    line=int(m["line"]),
                    level=m["level"],
                    message=m["msg"],
                )
            )
    return issues


# ---------------------------------------------------------------------------
# vulture
# ---------------------------------------------------------------------------

_VULTURE_RE = re.compile(
    r"^(?P<file>.+?):(?P<line>\d+):\s*(?P<msg>.+?)\s*\((?P<conf>\d+)%\s*confidence\)$"
)


@dataclass
class DeadCodeItem:
    file: str
    line: int
    message: str
    confidence: int

    def __str__(self) -> str:
        return f"{self.file}:{self.line}  {self.message}  ({self.confidence}% confidence)"


def parse_vulture(output: str) -> list[DeadCodeItem]:
    items: list[DeadCodeItem] = []
    for line in output.splitlines():
        m = _VULTURE_RE.match(line.strip())
        if m:
            items.append(
                DeadCodeItem(
                    file=m["file"],
                    line=int(m["line"]),
                    message=m["msg"],
                    confidence=int(m["conf"]),
                )
            )
    return items


# ---------------------------------------------------------------------------
# Summary builder
# ---------------------------------------------------------------------------

@dataclass
class QualitySummary:
    path: str
    style_issues: list[Issue] = field(default_factory=list)
    type_issues: list[MypyIssue] = field(default_factory=list)
    complexity_issues: list[Issue] = field(default_factory=list)
    dead_code_items: list[DeadCodeItem] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_markdown(self) -> str:
        lines: list[str] = [f"# Code Quality Report: `{self.path}`\n"]

        if self.errors:
            lines.append("## Errors running tools\n")
            for e in self.errors:
                lines.append(f"- {e}")
            lines.append("")

        # Summary table
        lines += [
            "## Summary\n",
            "| Analysis | Tool | Result |",
            "|---|---|---|",
            f"| PEP8 style | flake8 | {len(self.style_issues)} errors/warnings |",
            f"| Type hinting | mypy | {len(self.type_issues)} errors |",
            f"| Cyclomatic complexity | McCabe | {len(self.complexity_issues)} high-risk functions |",
            f"| Dead code | vulture | {len(self.dead_code_items)} unused items |",
            "",
        ]

        # Style detail
        lines.append("## PEP8 Style (flake8)\n")
        if self.style_issues:
            lines.append("| File | Line | Code | Message |")
            lines.append("|---|---|---|---|")
            for i in self.style_issues[:50]:
                lines.append(f"| `{i.file}` | {i.line} | `{i.code}` | {i.message} |")
            if len(self.style_issues) > 50:
                lines.append(f"| ... | | | *+{len(self.style_issues) - 50} more* |")
        else:
            lines.append("No style issues found.")
        lines.append("")

        # Type detail
        lines.append("## Type Hinting (mypy)\n")
        if self.type_issues:
            lines.append("| File | Line | Level | Message |")
            lines.append("|---|---|---|---|")
            for i in self.type_issues[:50]:
                lines.append(f"| `{i.file}` | {i.line} | {i.level} | {i.message} |")
            if len(self.type_issues) > 50:
                lines.append(f"| ... | | | *+{len(self.type_issues) - 50} more* |")
        else:
            lines.append("No type issues found.")
        lines.append("")

        # Complexity detail
        lines.append("## Cyclomatic Complexity (McCabe)\n")
        if self.complexity_issues:
            lines.append("| File | Line | Code | Message |")
            lines.append("|---|---|---|---|")
            for i in self.complexity_issues:
                lines.append(f"| `{i.file}` | {i.line} | `{i.code}` | {i.message} |")
        else:
            lines.append("No high-complexity functions found.")
        lines.append("")

        # Dead code detail
        lines.append("## Dead Code (vulture)\n")
        if self.dead_code_items:
            lines.append("| File | Line | Item | Confidence |")
            lines.append("|---|---|---|---|")
            for d in self.dead_code_items:
                lines.append(f"| `{d.file}` | {d.line} | {d.message} | {d.confidence}% |")
        else:
            lines.append("No dead code found.")
        lines.append("")

        return "\n".join(lines)
