"""Question tool — ask the user for input or approval."""

from __future__ import annotations

from typing import Any

from src.agent.tools.base import BaseTool, ToolResult


class QuestionTool(BaseTool):
    """Ask the user a question. Used for approvals and clarifications.

    The UI layer is responsible for actually displaying the question
    and collecting the answer. This tool just formats the request.
    """

    @property
    def name(self) -> str:
        return "question"

    @property
    def description(self) -> str:
        return (
            "Ask the user a question. Use this when you need clarification, "
            "approval for an action, or input that only the user can provide."
        )

    @property
    def input_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "question": {
                    "type": "string",
                    "description": "The question to ask the user.",
                },
                "options": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional list of choices. If provided, the user picks one.",
                },
            },
            "required": ["question"],
        }

    def execute(self, question: str, options: list[str] | None = None) -> ToolResult:
        """Return the question as a pending result.

        The orchestrator/UI layer should intercept this and present
        it to the user, then feed the answer back as a tool result.
        """
        metadata = {
            "is_question": True,
            "question": question,
            "options": options or [],
        }

        output = question
        if options:
            output += "\nOptions: " + ", ".join(options)

        return ToolResult(
            success=True,
            output=output,
            metadata=metadata,
        )
