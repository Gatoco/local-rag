"""Edit file tool — search/replace in existing files."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.agent.tools.base import BaseTool, ToolResult


class EditFileTool(BaseTool):
    """Edit a file by replacing exact strings."""

    @property
    def name(self) -> str:
        return "edit_file"

    @property
    def description(self) -> str:
        return (
            "Edit a file by replacing an exact string with a new string. "
            "The old_string must match EXACTLY (including indentation). "
            "Use read_file first to see the exact content."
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
                "old_string": {
                    "type": "string",
                    "description": "The exact string to replace (must match file content exactly).",
                },
                "new_string": {
                    "type": "string",
                    "description": "The replacement string.",
                },
            },
            "required": ["path", "old_string", "new_string"],
        }

    def __init__(self, workspace: str = ".") -> None:
        self.workspace = Path(workspace).resolve()

    def execute(self, path: str, old_string: str, new_string: str) -> ToolResult:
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
            content = full_path.read_text(encoding="utf-8")
        except Exception as e:
            return ToolResult(success=False, output="", error=f"Cannot read: {e}")

        if old_string not in content:
            return ToolResult(
                success=False,
                output="",
                error=f"String not found in {path}. Use read_file to see exact content.",
            )

        count = content.count(old_string)
        if count > 1:
            return ToolResult(
                success=False,
                output="",
                error=f"String found {count} times in {path}. Provide more context to make it unique.",
            )

        new_content = content.replace(old_string, new_string, 1)

        try:
            full_path.write_text(new_content, encoding="utf-8")
            return ToolResult(
                success=True,
                output=f"Edited {path}: replaced 1 occurrence",
                metadata={"path": str(full_path)},
            )
        except Exception as e:
            return ToolResult(success=False, output="", error=f"Write failed: {e}")
