"""Runners for code quality tools — in-process where possible, subprocess for mypy."""

from __future__ import annotations

import ast
import io
import os
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass


@dataclass
class ToolResult:
    tool: str
    stdout: str
    stderr: str
    returncode: int

    @property
    def output(self) -> str:
        return (self.stdout + self.stderr).strip()

    @property
    def ok(self) -> bool:
        return self.returncode == 0


def _run(cmd: list[str], timeout: int = 60) -> ToolResult:
    tool = cmd[0]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
        )
        return ToolResult(tool, proc.stdout, proc.stderr, proc.returncode)
    except FileNotFoundError:
        return ToolResult(tool, "", f"ERROR: '{tool}' not found. pip install {tool}", 127)
    except subprocess.TimeoutExpired:
        return ToolResult(tool, "", f"ERROR: '{tool}' timed out after {timeout}s", 1)


def run_flake8(path: str, max_line_length: int = 120) -> ToolResult:
    return _run([
        sys.executable, "-m", "flake8",
        path,
        "--max-line-length", str(max_line_length),
        "--statistics",
    ])


def run_mccabe(path: str, max_complexity: int = 10) -> ToolResult:
    try:
        import mccabe
        with open(path, encoding="utf-8") as f:
            source = f.read()
        tree = compile(source, path, "exec", ast.PyCF_ONLY_AST)
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(buf):
            visitor = mccabe.PathGraphingAstVisitor()
            visitor.preorder(tree, visitor)
        lines: list[str] = []
        for graph in visitor.graphs.values():
            if graph.complexity() > max_complexity:
                lines.append(
                    f"{path}:{graph.lineno}:1: C901 '{graph.entity}' is too complex ({graph.complexity()})"
                )
        output = "\n".join(lines)
        return ToolResult("mccabe", output, "", 0 if not lines else 1)
    except ImportError:
        return ToolResult("mccabe", "", "ERROR: 'mccabe' not found. pip install mccabe", 127)
    except SyntaxError as e:
        return ToolResult("mccabe", "", f"SyntaxError: {e}", 1)


def run_vulture(path: str, min_confidence: int = 80) -> ToolResult:
    try:
        import vulture as vulture_mod
        buf = io.StringIO()
        v = vulture_mod.Vulture(verbose=False)
        with redirect_stdout(buf), redirect_stderr(buf):
            v.scavenge([path])
        lines: list[str] = []
        for item in v.get_unused_code(min_confidence=min_confidence):
            lines.append(
                f"{item.filename}:{item.first_lineno}: "
                f"unused {item.typ} '{item.name}' ({item.confidence}% confidence)"
            )
        output = "\n".join(lines)
        return ToolResult("vulture", output, "", 0 if not lines else 1)
    except ImportError:
        return ToolResult("vulture", "", "ERROR: 'vulture' not found. pip install vulture", 127)
    except Exception as e:
        return ToolResult("vulture", "", str(e), 1)


def run_mypy(path: str, timeout: int = 60) -> ToolResult:
    return _run([
        sys.executable, "-m", "mypy",
        path,
        "--ignore-missing-imports",
        "--implicit-optional",
        "--disallow-incomplete-defs",
        "--disallow-untyped-defs",
    ], timeout=timeout)
