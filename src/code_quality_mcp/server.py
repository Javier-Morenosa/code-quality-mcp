"""MCP server exposing code quality tools."""

import asyncio
import os
import tempfile
from mcp.server.fastmcp import FastMCP

from code_quality_mcp.parsers import (
    QualitySummary,
    parse_complexity,
    parse_flake8,
    parse_mypy,
    parse_vulture,
)
from code_quality_mcp.runners import (
    run_flake8,
    run_mccabe,
    run_mypy,
    run_vulture,
)

mcp = FastMCP(
    "code-quality",
    instructions=(
        "These tools analyze Python code quality and generate read-only reports. "
        "NEVER modify, refactor, or fix any code. "
        "NEVER suggest code changes unless explicitly asked by the user. "
        "Your only job is to run the analysis and present the results as a report.\n\n"
        "IMPORTANT — when the user asks for a full analysis, call the tools ONE BY ONE "
        "in this order so the user sees progress: "
        "1) analyze_style, 2) analyze_complexity, 3) analyze_dead_code. "
        "Only use analyze_all if the user explicitly asks for a single combined report. "
        "Do NOT call analyze_types unless the user explicitly asks for type checking."
    ),
)

_workspace_root: str = ""


def _resolve(path: str) -> str:
    if os.path.isabs(path):
        resolved = os.path.normpath(path)
    elif _workspace_root:
        resolved = os.path.normpath(os.path.join(_workspace_root, path))
    else:
        resolved = os.path.abspath(path)

    if not os.path.exists(resolved):
        raise FileNotFoundError(
            f"Path not found: {resolved}. "
            "Use set_workspace to set the project root, or pass a full absolute path."
        )
    return resolved


async def _run(fn, *args):
    return await asyncio.get_running_loop().run_in_executor(None, fn, *args)


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

@mcp.tool()
def set_workspace(path: str) -> str:
    """Set the workspace root so relative paths resolve correctly.

    Args:
        path: Absolute path to the project root.
    """
    global _workspace_root
    if not os.path.isdir(path):
        return f"ERROR: '{path}' is not a valid directory."
    _workspace_root = os.path.normpath(path)
    return f"Workspace set to: {_workspace_root}"


@mcp.tool()
async def analyze_style(path: str, max_line_length: int = 120) -> str:
    """Check PEP8 style with flake8.

    Args:
        path: Absolute path to a Python file or directory.
        max_line_length: Max line length (default 120).
    """
    path = _resolve(path)
    result = await _run(run_flake8, path, max_line_length)
    issues = parse_flake8(result.output)
    if not issues:
        return f"flake8: no style issues found in `{path}`."
    lines = [f"## PEP8 Style — {len(issues)} issues\n",
             "| File | Line | Code | Message |", "|---|---|---|---|"]
    for i in issues[:100]:
        lines.append(f"| `{i.file}` | {i.line} | `{i.code}` | {i.message} |")
    if len(issues) > 100:
        lines.append(f"| ... | | | *+{len(issues) - 100} more* |")
    return "\n".join(lines)


@mcp.tool()
async def analyze_complexity(path: str, max_complexity: int = 10) -> str:
    """Check cyclomatic complexity with McCabe.

    Args:
        path: Absolute path to a Python file or directory.
        max_complexity: Complexity threshold (default 10).
    """
    path = _resolve(path)
    result = await _run(run_mccabe, path, max_complexity)
    issues = parse_complexity(result.output)
    if not issues:
        return f"McCabe: no functions exceed complexity {max_complexity} in `{path}`."
    lines = [f"## Cyclomatic Complexity — {len(issues)} high-risk functions\n",
             "| File | Line | Code | Message |", "|---|---|---|---|"]
    for i in issues:
        lines.append(f"| `{i.file}` | {i.line} | `{i.code}` | {i.message} |")
    return "\n".join(lines)


@mcp.tool()
async def analyze_dead_code(path: str, min_confidence: int = 80) -> str:
    """Find unused code with vulture.

    Args:
        path: Absolute path to a Python file or directory.
        min_confidence: Minimum confidence % to report (default 80).
    """
    path = _resolve(path)
    result = await _run(run_vulture, path, min_confidence)
    items = parse_vulture(result.output)
    if not items:
        return f"vulture: no dead code found in `{path}`."
    lines = [f"## Dead Code — {len(items)} unused items\n",
             "| File | Line | Item | Confidence |", "|---|---|---|---|"]
    for d in items:
        lines.append(f"| `{d.file}` | {d.line} | {d.message} | {d.confidence}% |")
    return "\n".join(lines)


@mcp.tool()
async def analyze_types(path: str) -> str:
    """Check type annotations with mypy. NOTE: this tool is slow (10-30s) on first run.

    Args:
        path: Absolute path to a Python file or directory.
    """
    path = _resolve(path)
    result = await _run(run_mypy, path)
    issues = parse_mypy(result.output)
    if not issues:
        return f"mypy: no type errors found in `{path}`."
    lines = [f"## Type Hinting — {len(issues)} issues\n",
             "| File | Line | Level | Message |", "|---|---|---|---|"]
    for i in issues[:100]:
        lines.append(f"| `{i.file}` | {i.line} | {i.level} | {i.message} |")
    if len(issues) > 100:
        lines.append(f"| ... | | | *+{len(issues) - 100} more* |")
    return "\n".join(lines)


@mcp.tool()
async def analyze_all(path: str, max_line_length: int = 120,
                      max_complexity: int = 10, min_confidence: int = 80) -> str:
    """Run flake8 + McCabe + vulture and return a consolidated report.
    Does NOT include mypy (use analyze_types separately — it is slow).

    Args:
        path: Absolute path to a Python file or directory.
        max_line_length: flake8 max line length (default 120).
        max_complexity: McCabe threshold (default 10).
        min_confidence: vulture confidence % (default 80).
    """
    path = _resolve(path)
    loop = asyncio.get_running_loop()
    r_style, r_complexity, r_vulture = await asyncio.gather(
        loop.run_in_executor(None, run_flake8, path, max_line_length),
        loop.run_in_executor(None, run_mccabe, path, max_complexity),
        loop.run_in_executor(None, run_vulture, path, min_confidence),
    )

    summary = QualitySummary(path=path)
    summary.style_issues = parse_flake8(r_style.output)
    summary.complexity_issues = parse_complexity(r_complexity.output)
    summary.dead_code_items = parse_vulture(r_vulture.output)
    return summary.to_markdown()


@mcp.tool()
async def analyze_content(content: str, filename: str = "snippet.py") -> str:
    """Run all checks on raw Python source code (use when you have file contents, not a path).

    Args:
        content: The full Python source code to analyze.
        filename: Filename hint for display (default: snippet.py).
    """
    suffix = os.path.splitext(filename)[1] or ".py"
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=suffix, prefix="cq_", delete=False, encoding="utf-8"
    ) as tmp:
        tmp.write(content)
        tmp_path = tmp.name

    try:
        loop = asyncio.get_running_loop()
        r_style, r_complexity, r_vulture = await asyncio.gather(
            loop.run_in_executor(None, run_flake8, tmp_path, 120),
            loop.run_in_executor(None, run_mccabe, tmp_path, 10),
            loop.run_in_executor(None, run_vulture, tmp_path, 80),
        )
    finally:
        os.unlink(tmp_path)

    summary = QualitySummary(path=filename)
    summary.style_issues = parse_flake8(r_style.output)
    summary.complexity_issues = parse_complexity(r_complexity.output)
    summary.dead_code_items = parse_vulture(r_vulture.output)
    return summary.to_markdown()


if __name__ == "__main__":
    mcp.run()
