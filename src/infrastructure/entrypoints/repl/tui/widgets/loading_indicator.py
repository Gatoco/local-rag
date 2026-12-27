"""Loading indicator widget with animation."""

from textual.widgets import Static
from textual.timer import Timer


class LoadingIndicator(Static):
    """Shows while waiting for LLM response with animated spinner."""

    SPINNER_FRAMES = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
    MESSAGE = " Thinking..."

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.is_loading = False
        self._frame = 0
        self._timer: Timer | None = None

    def show(self) -> None:
        """Show loading indicator with animation."""
        self.is_loading = True
        self._frame = 0
        self.display = True
        self._start_animation()

    def hide(self) -> None:
        """Hide loading indicator."""
        self.is_loading = False
        self._stop_animation()
        self.display = False

    def _start_animation(self) -> None:
        """Start the spinner animation."""
        self._timer = self.set_interval(0.1, self._advance_frame)

    def _stop_animation(self) -> None:
        """Stop the spinner animation."""
        if self._timer:
            self._timer.stop()
            self._timer = None

    def _advance_frame(self) -> None:
        """Advance to the next spinner frame."""
        self._frame = (self._frame + 1) % len(self.SPINNER_FRAMES)
        self.update(f"[cyan]{self.SPINNER_FRAMES[self._frame]}[/cyan]{self.MESSAGE}")