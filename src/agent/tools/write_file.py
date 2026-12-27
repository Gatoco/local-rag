"""Write file tool — create or overwrite files."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.agent.tools.base import BaseTool, ToolResult


class WriteFileTool(BaseTool):
    """Write content to a file (create or overwrite)."""

    @property
    def name(self) -> str:
        return "write_file"

    @property
    def description(self) -> str:
        return (
            "Write content to a file. Creates the file if it doesn't exist, "
            "overwrites if it does. Creates parent directories as needed."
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
                "content": {
                    "type": "string",
                    "description": "Content to write to the file.",
                },
            },
            "required": ["path", "content"],
        }

    def __init__(self, workspace: str = ".") -> None:
        self.workspace = Path(workspace).resolve()

    def execute(self, path: str, content: str) -> ToolResult:
        full_path = (self.workspace / path).resolve()

        # Security: confine to workspace
        try:
            full_path.relative_to(self.workspace)
        except ValueError:
            return ToolResult(success=False, output="", error=f"Path outside workspace: {path}")

        # Security: don't overwrite certain files
        if full_path.name in (".env", ".env.local", ".env.production"):
            return ToolResult(
                success=False, output="", error=f"Cannot write to {path} (protected file)"
            )

        try:
            full_path.parent.mkdir(parents=True, exist_ok=True)
            full_path.write_text(content, encoding="utf-8")
            lines = content.count("\n") + 1
            return ToolResult(
                success=True,
                output=f"Wrote {lines} lines to {path}",
                metadata={"path": str(full_path), "lines": lines},
            )
        except Exception as e:
            return ToolResult(success=False, output="", error=f"Write failed: {e}")
