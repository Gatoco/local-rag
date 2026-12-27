"""Bash tool — execute shell commands with user confirmation."""

from __future__ import annotations

import shlex
import subprocess
from pathlib import Path
from typing import Any

from src.agent.tools.base import BaseTool, ToolResult

# Commands allowed without extra warning
DEFAULT_ALLOWLIST = frozenset(
    {
        "git",
        "ls",
        "cat",
        "head",
        "tail",
        "grep",
        "find",
        "wc",
        "echo",
        "mkdir",
        "cp",
        "mv",
        "touch",
        "rm",
        "rmdir",
        "python",
        "python3",
        "pytest",
        "ruff",
        "black",
        "mypy",
        "pip",
        "uv",
        "tree",
        "file",
        "du",
        "df",
        "ps",
        "top",
        "htop",
        "env",
        "which",
        "whoami",
        "date",
        "uname",
        "hostname",
        "curl",
        "wget",
        "tar",
        "gzip",
        "gunzip",
        "zip",
        "unzip",
        "diff",
        "sort",
        "uniq",
        "tr",
        "cut",
        "awk",
        "sed",
        "xargs",
        "tee",
        "less",
        "more",
        "nano",
        "vim",
        "code",
        "cd",
        "pwd",
        "ln",
        "readlink",
        "realpath",
        "basename",
        "dirname",
    }
)

# Dangerous commands that always require extra warning
DANGEROUS_COMMANDS = frozenset(
    {
        "rm",
        "rmdir",
        "dd",
        "mkfs",
        "fdisk",
        "format",
        "shutdown",
        "reboot",
        "halt",
        "poweroff",
        "chmod",
        "chown",
        "chgrp",
        "kill",
        "killall",
        "pkill",
        "sudo",
        "su",
        "doas",
        "passwd",
        "useradd",
        "userdel",
        "usermod",
        "iptables",
        "ip6tables",
        "nft",
        "systemctl",
        "service",
    }
)

# Shell metacharacters that are never allowed
SHELL_METACHARS = frozenset(";|&$`<>(){}\\\n\r")


def _contains_metachars(s: str) -> bool:
    return any(ch in s for ch in SHELL_METACHARS)


class BashTool(BaseTool):
    """Execute shell commands with user confirmation."""

    @property
    def name(self) -> str:
        return "bash"

    @property
    def description(self) -> str:
        return (
            "Execute a shell command. Each command requires user approval. "
            "Commands are executed in the workspace directory."
        )

    @property
    def input_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "The shell command to execute.",
                },
                "description": {
                    "type": "string",
                    "description": "Brief description of what this command does.",
                },
                "timeout": {
                    "type": "integer",
                    "description": "Timeout in seconds. Default: 60",
                    "default": 60,
                },
            },
            "required": ["command", "description"],
        }

    def __init__(self, workspace: str = ".", allowlist: frozenset | None = None) -> None:
        self.workspace = Path(workspace).resolve()
        self.allowlist = allowlist or DEFAULT_ALLOWLIST

    def execute(self, command: str, description: str, timeout: int = 60) -> ToolResult:
        """Execute a shell command. Note: this tool signals that approval is needed
        via metadata. The orchestrator or UI handles the actual approval prompt."""
        cmd = command.strip()
        if not cmd:
            return ToolResult(success=False, output="", error="Empty command")

        # Parse command
        try:
            argv = shlex.split(cmd)
        except ValueError as e:
            return ToolResult(success=False, output="", error=f"Invalid command: {e}")

        if not argv:
            return ToolResult(success=False, output="", error="Empty command")

        # Check for shell metacharacters
        for arg in argv[1:]:
            if _contains_metachars(arg):
                return ToolResult(
                    success=False,
                    output="",
                    error=f"Shell metacharacters not allowed in arguments: {arg[:50]}",
                )

        cmd_name = argv[0]
        is_dangerous = cmd_name in DANGEROUS_COMMANDS
        is_allowed = cmd_name in self.allowlist

        if not is_allowed:
            return ToolResult(
                success=False,
                output="",
                error=f"Command '{cmd_name}' not in allowlist. "
                f"Allowed: {sorted(self.allowlist)[:20]}...",
                metadata={"requires_approval": True, "dangerous": True},
            )

        # Build result metadata for the approval flow
        metadata = {
            "requires_approval": True,
            "dangerous": is_dangerous,
            "command": cmd,
            "description": description,
            "argv": argv,
        }

        try:
            result = subprocess.run(
                argv,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=str(self.workspace),
                env={"PATH": "/usr/bin:/usr/local/bin:/bin"},
                shell=False,
            )

            output = result.stdout
            if result.stderr:
                output += f"\nSTDERR: {result.stderr}"

            return ToolResult(
                success=result.returncode == 0,
                output=output.strip() or "(no output)",
                error=result.stderr if result.returncode != 0 else None,
                metadata={
                    **metadata,
                    "returncode": result.returncode,
                },
            )

        except subprocess.TimeoutExpired:
            return ToolResult(
                success=False,
                output="",
                error=f"Command timed out after {timeout}s",
                metadata=metadata,
            )
        except FileNotFoundError:
            return ToolResult(
                success=False,
                output="",
                error=f"Command not found: {cmd_name}",
                metadata=metadata,
            )
        except Exception as e:
            return ToolResult(
                success=False,
                output="",
                error=f"Execution error: {e}",
                metadata=metadata,
            )
