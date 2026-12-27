"""Git operations tool — status, diff, log, commit."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from src.agent.tools.base import BaseTool, ToolResult


class GitOpsTool(BaseTool):
    """Git operations: status, diff, log, commit."""

    @property
    def name(self) -> str:
        return "git"

    @property
    def description(self) -> str:
        return (
            "Git operations: status (show changed files), diff (show changes), "
            "log (show recent commits), commit (create a commit)."
        )

    @property
    def input_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "Git action: status, diff, log, or commit",
                    "enum": ["status", "diff", "log", "commit"],
                },
                "message": {
                    "type": "string",
                    "description": "Commit message (required for commit action).",
                },
                "count": {
                    "type": "integer",
                    "description": "Number of log entries. Default: 10",
                    "default": 10,
                },
            },
            "required": ["action"],
        }

    def __init__(self, workspace: str = ".") -> None:
        self.workspace = Path(workspace).resolve()

    def execute(self, action: str, message: str = "", count: int = 10) -> ToolResult:
        if action == "status":
            return self._git_status()
        elif action == "diff":
            return self._git_diff()
        elif action == "log":
            return self._git_log(count)
        elif action == "commit":
            if not message:
                return ToolResult(success=False, output="", error="Commit message required")
            return self._git_commit(message)
        else:
            return ToolResult(success=False, output="", error=f"Unknown action: {action}")

    def _run_git(self, args: list[str], timeout: int = 30) -> tuple[str, str, int]:
        """Run a git command and return (stdout, stderr, returncode)."""
        try:
            result = subprocess.run(
                ["git"] + args,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=str(self.workspace),
            )
            return result.stdout.strip(), result.stderr.strip(), result.returncode
        except subprocess.TimeoutExpired:
            return "", "Timeout", 124
        except Exception as e:
            return "", str(e), 1

    def _git_status(self) -> ToolResult:
        out, err, code = self._run_git(["status", "-s"])
        if code != 0:
            return ToolResult(success=False, output="", error=f"git status failed: {err}")
        if not out:
            return ToolResult(success=True, output="Working tree clean")
        return ToolResult(success=True, output=f"Changed files:\n{out}")

    def _git_diff(self) -> ToolResult:
        out, err, code = self._run_git(["diff"])
        if code != 0:
            return ToolResult(success=False, output="", error=f"git diff failed: {err}")
        if not out:
            return ToolResult(success=True, output="No changes")
        # Truncate large diffs
        if len(out) > 4000:
            out = out[:4000] + "\n... (truncated)"
        return ToolResult(success=True, output=out)

    def _git_log(self, count: int) -> ToolResult:
        out, err, code = self._run_git(["log", "--oneline", "-n", str(count)])
        if code != 0:
            return ToolResult(success=False, output="", error=f"git log failed: {err}")
        return ToolResult(success=True, output=f"Last {count} commits:\n{out}")

    def _git_commit(self, message: str) -> ToolResult:
        # Check if there's anything to commit
        out, _, code = self._run_git(["status", "-s"])
        if code != 0:
            return ToolResult(success=False, output="", error="Cannot check git status")
        if not out.strip():
            return ToolResult(success=True, output="Nothing to commit — working tree clean")

        # Stage all and commit
        _, err, code = self._run_git(["add", "-A"])
        if code != 0:
            return ToolResult(success=False, output="", error=f"git add failed: {err}")

        _, err, code = self._run_git(["commit", "-m", message])
        if code != 0:
            return ToolResult(success=False, output="", error=f"git commit failed: {err}")

        return ToolResult(success=True, output=f"Committed: {message}")
