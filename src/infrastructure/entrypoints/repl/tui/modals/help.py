"""Help screen for displaying commands."""

from textual.binding import Binding
from textual.screen import ModalScreen
from textual.widgets import Static


class HelpModal(ModalScreen):
    """Modal showing help and commands."""

    BINDINGS = [
        Binding("escape", "dismiss", "Close"),
        Binding("h", "dismiss", "Close"),
        Binding("question_mark", "dismiss", "Close"),
    ]

    def compose(self):
        help_text = """
[bold cyan]LOCAL-RAG Commands[/bold cyan]

[yellow]Mode & Provider[/yellow]
  /mode <local|cloud>   - Switch between local and cloud
  /provider <name>      - Set cloud provider (minimax, groq, openai, etc.)
  /model <name>         - Set model for current provider
  /providers            - List available providers
  /models               - List models for current provider

[yellow]RAG[/yellow]
  /rag <on|off>         - Toggle RAG on/off
  /rag topk <n>         - Set number of documents (1-20)
  /index [--reindex]    - Index documents
  /stats                - Show index statistics

[yellow]Work Mode[/yellow]
  /agent <on|off>       - Toggle agent mode (tool usage)
  /plan                 - Switch to plan mode (thinking)
  /build                - Switch to build mode (execution)
  /tokens               - Show token usage

[yellow]UI[/yellow]
  /theme <dark|light>   - Change theme
  /clear                - Clear chat history
  /help, /?             - Show this help

[yellow]Navigation[/yellow]
  Up/Down               - Navigate command history
  Tab                   - Autocomplete command
  Shift+Enter           - New line in input
  Ctrl+L                - Clear screen
  Ctrl+Shift+C          - Copy selected text
  Ctrl+Shift+V          - Paste from clipboard
  Ctrl+Shift+X          - Toggle changes panel
  Ctrl+P                - Provider selection
  Esc                   - Interrupt / Show help
  Ctrl+C                - Cancel / Exit

[dim]Press Esc, h, or ? to close[/dim]
"""
        yield Static(help_text.strip(), id="help-content")

    def action_dismiss(self) -> None:
        """Close the modal."""
        self.dismiss()
