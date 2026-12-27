"""Message list widget for displaying chat history."""

from datetime import datetime
from typing import Any

from rich.console import Console
from rich.markdown import Markdown
from textual.message import Message
from textual.scroll_view import ScrollView


class MessageRendered(Message):
    """Message was rendered."""
    pass


class MessageList(ScrollView):
    """Scrollable list of chat messages with markdown support."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._messages: list[dict[str, Any]] = []
        self._rich_console = Console()

    def add_user_message(self, content: str, timestamp: datetime | None = None) -> None:
        """Add a user message."""
        msg = {
            "role": "user",
            "content": content,
            "timestamp": timestamp or datetime.now(),
        }
        self._messages.append(msg)
        self.refresh()
        self.scroll_end(animate=True)

    def add_assistant_message(
        self,
        content: str,
        sources: list[str] | None = None,
        timestamp: datetime | None = None,
    ) -> None:
        """Add an assistant message with markdown rendering."""
        msg = {
            "role": "assistant",
            "content": content,
            "sources": sources or [],
            "timestamp": timestamp or datetime.now(),
        }
        self._messages.append(msg)
        self.refresh()
        self.scroll_end(animate=True)

    def add_system_message(self, content: str, timestamp: datetime | None = None) -> None:
        """Add a system message."""
        msg = {
            "role": "system",
            "content": content,
            "timestamp": timestamp or datetime.now(),
        }
        self._messages.append(msg)
        self.refresh()
        self.scroll_end(animate=True)

    def update_last_assistant(self, content: str) -> None:
        """Update the last assistant message (for streaming)."""
        if self._messages and self._messages[-1]["role"] == "assistant":
            self._messages[-1]["content"] = content
            self.refresh()

    def clear_messages(self) -> None:
        """Clear all messages."""
        self._messages.clear()
        self.refresh()

    def get_messages(self) -> list[dict[str, Any]]:
        """Get all messages."""
        return self._messages.copy()

    def render_message(self, msg: dict[str, Any]) -> str:
        """Render a single message."""
        role = msg["role"]
        content = msg["content"]
        sources = msg.get("sources", [])
        timestamp = msg.get("timestamp")
        time_str = timestamp.strftime("%H:%M") if timestamp else ""

        if role == "user":
            lines = content.split("\n")
            first_line = lines[0][:100] + ("..." if len(lines[0]) > 100 or len(lines) > 1 else "")
            return f"[cyan]❯[/cyan] [bold cyan]{first_line}[/bold cyan]"

        elif role == "assistant":
            from io import StringIO
            md = Markdown(content, code_theme="monokai")
            output = StringIO()
            console = Console(file=output)
            console.print(md)
            rendered = output.getvalue()
            sources_str = ""
            if sources:
                unique_sources = list(dict.fromkeys(sources))[:3]
                sources_str = f"\n[dim]Sources: {', '.join(unique_sources)}[/dim]"
            time_str_formatted = f"\n[dim]{time_str}[/dim]" if time_str else ""
            return f"{rendered}{sources_str}{time_str_formatted}"

        elif role == "system":
            return f"[yellow]●[/yellow] [dim]{content}[/dim]"

        return content

    def render(self) -> str:
        """Render all messages."""
        if not self._messages:
            return "[dim]Ask a question or type /help for commands[/dim]"

        output_parts = []
        for msg in self._messages:
            rendered = self.render_message(msg)
            output_parts.append(rendered)
            output_parts.append("")

        return "\n".join(output_parts)
