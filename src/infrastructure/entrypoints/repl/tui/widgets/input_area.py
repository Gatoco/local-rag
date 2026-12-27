"""Input area widget for chat TUI."""

from textual.events import Key
from textual.message import Message
from textual.widgets import TextArea


class InputSubmitted(Message):
    """User submitted input."""

    def __init__(self, text: str) -> None:
        super().__init__()
        self.text = text


class InputArea(TextArea):
    """Growing textarea for user input with prompt."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.prompt_text = "❯ "
        self._submit_keys = {"enter"}
        self._line_key = {"shift+enter"}

    def on_mount(self) -> None:
        """Set initial focus."""
        self.focus()

    def on_key(self, event: Key) -> None:
        """Handle key events."""
        if event.key == "shift+enter":
            event.prevent_default()
            self.insert("\n")
        elif event.key == "ctrl+shift+c":
            event.prevent_default()
            self._copy_selected()
        elif event.key == "ctrl+shift+v":
            event.prevent_default()
            self._paste_clipboard()
        elif event.key == "enter":
            event.prevent_default()
            text = self.text.strip()
            if text:
                self.post_message(InputSubmitted(text))
                self.clear()

    async def _copy_selected(self) -> None:
        """Copy selected text or entire content to clipboard."""
        selected = self.selected_text
        text = selected if selected else self.text
        if text:
            await self.app.copy_to_clipboard(text)

    async def _paste_clipboard(self) -> None:
        """Paste from clipboard at cursor position."""
        text = await self.app.paste_from_clipboard()
        if text:
            self.insert(text)

    def clear(self) -> None:
        """Clear the input."""
        self.text = ""

    @property
    def has_content(self) -> bool:
        """Check if input has content."""
        return bool(self.text.strip())

    def get_content(self) -> str:
        """Get input content."""
        return self.text.strip()
