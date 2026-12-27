"""Agent memory — conversation history with summarization for long sessions."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class MemoryEntry:
    """A single entry in the agent's memory."""

    role: str  # "user", "assistant", "tool", "system"
    content: str
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    tool_name: str | None = None
    metadata: dict = field(default_factory=dict)


class AgentMemory:
    """Conversation memory for the agent.

    Stores all messages in the conversation. For long conversations,
    older messages can be summarized to stay within context limits.
    """

    def __init__(self, max_entries: int = 100) -> None:
        self._entries: list[MemoryEntry] = []
        self._max_entries = max_entries

    def add(self, role: str, content: str, tool_name: str | None = None, **metadata) -> None:
        """Add a message to memory."""
        entry = MemoryEntry(
            role=role,
            content=content,
            tool_name=tool_name,
            metadata=metadata,
        )
        self._entries.append(entry)

        # Keep memory bounded
        if len(self._entries) > self._max_entries:
            self._entries = self._entries[-self._max_entries :]

    def get_history(self) -> list[dict]:
        """Get conversation history as a list of dicts."""
        return [
            {
                "role": e.role,
                "content": e.content,
                "tool_name": e.tool_name,
                "timestamp": e.timestamp,
                **e.metadata,
            }
            for e in self._entries
        ]

    def get_recent(self, n: int = 10) -> list[dict]:
        """Get the last n entries."""
        return [
            {
                "role": e.role,
                "content": e.content,
                "tool_name": e.tool_name,
                "timestamp": e.timestamp,
                **e.metadata,
            }
            for e in self._entries[-n:]
        ]

    def clear(self) -> None:
        """Clear all memory."""
        self._entries.clear()

    def __len__(self) -> int:
        return len(self._entries)

    def format_for_prompt(self, max_entries: int = 20) -> str:
        """Format recent memory as a prompt-friendly string."""
        entries = self._entries[-max_entries:]
        if not entries:
            return "(no previous messages)"

        lines = []
        for e in entries:
            prefix = f"[{e.role}]"
            if e.tool_name:
                prefix += f" (tool: {e.tool_name})"
            # Truncate long entries
            content = e.content[:500] + "..." if len(e.content) > 500 else e.content
            lines.append(f"{prefix} {content}")

        return "\n".join(lines)
