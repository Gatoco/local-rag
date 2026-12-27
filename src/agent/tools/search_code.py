"""Search code tool — grep-like pattern search in the workspace."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from src.agent.tools.base import BaseTool, ToolResult

SKIP_DIRS = {
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    ".git",
    ".venv",
    "node_modules",
    "dist",
    "build",
    ".eggs",
    "egg-info",
    ".tox",
    ".nox",
    "venv",
    "env",
}


class SearchCodeTool(BaseTool):
    """Search for patterns in source code files."""

    @property
    def name(self) -> str:
        return "search_code"

    @property
    def description(self) -> str:
        return (
            "Search for text patterns in source code files (grep-like). "
            "Supports regex. Useful for finding where a function is used, "
            "tracking TODOs, finding imports, etc."
        )

    @property
    def input_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Text or regex pattern to search for.",
                },
                "regex": {
                    "type": "boolean",
                    "description": "Treat query as regex. Default: false",
                    "default": False,
                },
                "case_sensitive": {
                    "type": "boolean",
                    "description": "Case-sensitive search. Default: false",
                    "default": False,
                },
                "file_pattern": {
                    "type": "string",
                    "description": "Glob pattern to filter files (e.g. '*.py'). Default: all source files",
                    "default": "",
                },
                "max_results": {
                    "type": "integer",
                    "description": "Max results to return. Default: 30",
                    "default": 30,
                },
            },
            "required": ["query"],
        }

    def __init__(self, workspace: str = ".") -> None:
        self.workspace = Path(workspace).resolve()

    def execute(
        self,
        query: str,
        regex: bool = False,
        case_sensitive: bool = False,
        file_pattern: str = "",
        max_results: int = 30,
    ) -> ToolResult:
        flags = 0 if case_sensitive else re.IGNORECASE
        if regex:
            try:
                pattern = re.compile(query, flags)
            except re.error as e:
                return ToolResult(success=False, output="", error=f"Invalid regex: {e}")
        else:
            pattern = re.compile(re.escape(query), flags)

        results: list[str] = []
        files_scanned = 0

        for fpath in self.workspace.rglob("*"):
            if not fpath.is_file():
                continue
            if any(d in fpath.parts for d in SKIP_DIRS):
                continue
            if fpath.stat().st_size > 5_000_000:
                continue
            if file_pattern and not fpath.match(file_pattern):
                continue

            files_scanned += 1
            try:
                lines = fpath.read_text(encoding="utf-8", errors="ignore").split("\n")
            except Exception:
                continue

            rel = str(fpath.relative_to(self.workspace))
            for i, line in enumerate(lines, 1):
                if pattern.search(line):
                    results.append(f"{rel}:{i}: {line.rstrip()[:120]}")
                    if len(results) >= max_results:
                        break
            if len(results) >= max_results:
                break

        if not results:
            return ToolResult(
                success=True,
                output=f"No matches for '{query}' (scanned {files_scanned} files)",
            )

        return ToolResult(
            success=True,
            output=f"Found {len(results)} matches (scanned {files_scanned} files):\n"
            + "\n".join(results),
            metadata={"files_scanned": files_scanned, "count": len(results)},
        )
