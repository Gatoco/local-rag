"""Footer widget showing keyboard shortcuts."""

from textual.widgets import Static


class FooterWidget(Static):
    """Footer with keyboard shortcuts hints."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

    def render(self) -> str:
        return "[dim]Ctrl+P: Provider  │  Ctrl+Shift+C: Copy  │  Ctrl+Shift+V: Paste  │  Ctrl+Shift+X: Changes  │  Esc: Help  │  Ctrl+C: Exit[/dim]"
