"""Glob tool — find files by name pattern."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.agent.tools.base import BaseTool, ToolResult


class GlobTool(BaseTool):
    """Find files matching a glob pattern."""

    @property
    def name(self) -> str:
        return "glob"

    @property
    def description(self) -> str:
        return (
            "Find files by name pattern (glob). "
            "Returns matching file paths relative to workspace root."
        )

    @property
    def input_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "pattern": {
                    "type": "string",
                    "description": "Glob pattern (e.g. '**/*.py', 'src/**/*.ts', '*.md')",
                },
            },
            "required": ["pattern"],
        }

    def __init__(self, workspace: str = ".") -> None:
        self.workspace = Path(workspace).resolve()

    def execute(self, pattern: str) -> ToolResult:
        try:
            matches = sorted(self.workspace.glob(pattern))
        except Exception as e:
            return ToolResult(success=False, output="", error=f"Invalid glob pattern: {e}")

        # Filter out directories and hidden files
        files = []
        for m in matches:
            if m.is_file() and not any(p.startswith(".") for p in m.parts):
                rel = str(m.relative_to(self.workspace))
                files.append(rel)

        if not files:
            return ToolResult(success=True, output=f"No files matching '{pattern}'")

        # Limit output
        if len(files) > 50:
            return ToolResult(
                success=True,
                output=f"Found {len(files)} files (showing first 50):\n" + "\n".join(files[:50]),
            )

        return ToolResult(
            success=True,
            output=f"Found {len(files)} files:\n" + "\n".join(files),
        )
