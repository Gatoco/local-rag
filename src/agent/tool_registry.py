"""Tool registry — holds all available tools and generates prompt descriptions."""

from __future__ import annotations

from typing import Any

from src.agent.tools.base import BaseTool


class ToolRegistry:
    """Registry of tools available to the agent.

    Usage:
        registry = ToolRegistry()
        registry.register(ReadFileTool())
        registry.register(BashTool())

        # Generate prompt for LLM
        prompt = registry.to_prompt()

        # Execute a tool by name
        result = registry.execute("read_file", path="src/main.py")
    """

    def __init__(self) -> None:
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        """Register a tool."""
        self._tools[tool.name] = tool

    def get(self, name: str) -> BaseTool | None:
        """Get a tool by name."""
        return self._tools.get(name)

    def list_tools(self) -> list[BaseTool]:
        """List all registered tools."""
        return list(self._tools.values())

    def list_names(self) -> list[str]:
        """List all tool names."""
        return list(self._tools.keys())

    def to_prompt(self) -> str:
        """Generate a prompt block describing all tools."""
        blocks = [tool.to_prompt_block() for tool in self._tools.values()]
        return "\n\n".join(blocks)

    def execute(self, name: str, **kwargs: Any) -> dict[str, Any]:
        """Execute a tool by name.

        Returns:
            Dict with keys: success, output, error, metadata
        """
        tool = self._tools.get(name)
        if tool is None:
            return {
                "success": False,
                "output": "",
                "error": f"Tool '{name}' not found. Available: {self.list_names()}",
                "metadata": {},
            }

        try:
            result = tool.execute(**kwargs)
            return {
                "success": result.success,
                "output": result.output,
                "error": result.error,
                "metadata": result.metadata,
            }
        except TypeError as e:
            return {
                "success": False,
                "output": "",
                "error": f"Invalid arguments for '{name}': {e}",
                "metadata": {},
            }
        except Exception as e:
            return {
                "success": False,
                "output": "",
                "error": f"Tool '{name}' failed: {e}",
                "metadata": {},
            }
