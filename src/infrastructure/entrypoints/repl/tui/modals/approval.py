"""Approval modal for bash commands and user questions."""

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Label


class ApprovalModal(ModalScreen[bool]):
    """Modal to approve or deny a bash command."""

    def __init__(self, command: str, description: str, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._command = command
        self._description = description

    def compose(self) -> ComposeResult:
        with Vertical(id="approval-dialog"):
            yield Label("[bold yellow]⚠ Approval Required[/bold yellow]")
            yield Label(f"[bold]Description:[/bold] {self._description}")
            yield Label(f"[bold]Command:[/bold] [cyan]{self._command}[/cyan]")
            yield Label("[dim]Do you want to allow this command?[/dim]")
            yield Button("Approve", variant="success", id="approve")
            yield Button("Deny", variant="error", id="deny")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "approve":
            self.dismiss(True)
        else:
            self.dismiss(False)


class QuestionModal(ModalScreen[str]):
    """Modal to ask the user a question."""

    def __init__(self, question: str, options: list[str] | None = None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._question = question
        self._options = options or []

    def compose(self) -> ComposeResult:
        with Vertical(id="question-dialog"):
            yield Label("[bold cyan]❓ Question[/bold cyan]")
            yield Label(self._question)
            if self._options:
                for opt in self._options:
                    yield Button(opt, id=f"opt_{opt}")
            else:
                yield Button("OK", id="ok")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "ok":
            self.dismiss("OK")
        elif event.button.id and event.button.id.startswith("opt_"):
            self.dismiss(event.button.id[4:])
