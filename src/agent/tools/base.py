"""Base tool interface for the agent."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolResult:
    """Result of a tool execution."""

    success: bool
    output: str
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class BaseTool(ABC):
    """Abstract base class for agent tools.

    Each tool has a name, description (for the LLM prompt),
    and a JSON schema describing its input parameters.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique tool name."""
        ...

    @property
    @abstractmethod
    def description(self) -> str:
        """Human-readable description for the LLM."""
        ...

    @property
    @abstractmethod
    def input_schema(self) -> dict[str, Any]:
        """JSON Schema for the tool's parameters."""
        ...

    @abstractmethod
    def execute(self, **kwargs: Any) -> ToolResult:
        """Execute the tool with given arguments.

        Args:
            **kwargs: Arguments matching input_schema.

        Returns:
            ToolResult with success status, output, and optional error.
        """
        ...

    def to_prompt_block(self) -> str:
        """Format this tool as a prompt block for the LLM."""
        props = self.input_schema.get("properties", {})
        required = self.input_schema.get("required", [])
        params = []
        for name, spec in props.items():
            type_ = spec.get("type", "any")
            desc = spec.get("description", "")
            req = " (required)" if name in required else ""
            params.append(f"  {name}: {type_}{req} — {desc}")

        params_str = "\n".join(params) if params else "  (no parameters)"
        return f"### {self.name}\n{self.description}\nParameters:\n{params_str}"
