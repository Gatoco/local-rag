"""Read file tool — read file contents with line range support."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.agent.tools.base import BaseTool, ToolResult


class ReadFileTool(BaseTool):
    """Read a file from the workspace."""

    @property
    def name(self) -> str:
        return "read_file"

    @property
    def description(self) -> str:
        return (
            "Read the contents of a file. You can specify a line range "
            "to read only a portion of the file."
        )

    @property
    def input_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Path to the file, relative to workspace root.",
                },
                "start_line": {
                    "type": "integer",
                    "description": "First line to read (1-indexed). Default: 1",
                    "default": 1,
                },
                "end_line": {
                    "type": "integer",
                    "description": "Last line to read (inclusive). Default: reads up to 200 lines.",
                },
                "max_lines": {
                    "type": "integer",
                    "description": "Maximum lines to read. Default: 200",
                    "default": 200,
                },
            },
            "required": ["path"],
        }

    def __init__(self, workspace: str = ".") -> None:
        self.workspace = Path(workspace).resolve()

    def execute(
        self,
        path: str,
        start_line: int = 1,
        end_line: int | None = None,
        max_lines: int = 200,
    ) -> ToolResult:
        full_path = (self.workspace / path).resolve()

        # Security: confine to workspace
        try:
            full_path.relative_to(self.workspace)
        except ValueError:
            return ToolResult(success=False, output="", error=f"Path outside workspace: {path}")

        if not full_path.exists():
            return ToolResult(success=False, output="", error=f"File not found: {path}")
        if not full_path.is_file():
            return ToolResult(success=False, output="", error=f"Not a file: {path}")

        try:
            lines = full_path.read_text(encoding="utf-8", errors="replace").split("\n")
        except Exception as e:
            return ToolResult(success=False, output="", error=f"Cannot read: {e}")

        total = len(lines)
        if end_line is None:
            end_line = min(start_line + max_lines - 1, total)
        start_line = max(1, start_line)
        end_line = min(end_line, total)

        snippet = "\n".join(lines[start_line - 1 : end_line])
        header = f"# {path} (lines {start_line}-{end_line} of {total})"

        return ToolResult(
            success=True,
            output=f"{header}\n{snippet}",
            metadata={"total_lines": total, "start": start_line, "end": end_line},
        )
