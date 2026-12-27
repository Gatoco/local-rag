"""Log panel widget for displaying application logs."""

from logging import LogRecord
from typing import Callable

from rich.table import Table
from rich.text import Text
from textual.containers import Container
from textual.message import Message
from textual.scroll_view import ScrollView
from textual.widgets import Static


class LogPanelMessage(Message):
    """Message posted when log panel visibility changes."""

    def __init__(self, visible: bool) -> None:
        super().__init__()
        self.visible = visible


class LogEntry(Static):
    """Single log entry widget."""

    def __init__(self, level: str, message: str, timestamp: str) -> None:
        super().__init__()
        self.level = level
        self.message = message
        self.timestamp = timestamp

    def render(self) -> str:
        color = {
            "DEBUG": "dim",
            "INFO": "cyan",
            "WARNING": "yellow",
            "ERROR": "red",
            "CRITICAL": "red bold",
        }.get(self.level, "white")

        return f"[dim]{self.timestamp}[/dim] [{color}]{self.level:8}[/{color}] {self.message}"


class LogPanel(Container):
    """Side panel for displaying logs."""

    CSS_CLASS = "log-panel"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._logs: list[tuple[str, str, str]] = []
        self._max_logs = 500
        self._on_toggle: Callable[[bool], None] | None = None

    def set_toggle_callback(self, callback: Callable[[bool], None]) -> None:
        """Set callback for visibility changes."""
        self._on_toggle = callback

    def add_log(self, level: str, message: str, timestamp: str) -> None:
        """Add a log entry."""
        self._logs.append((level, message, timestamp))
        if len(self._logs) > self._max_logs:
            self._logs.pop(0)
        self.refresh()

    def clear_logs(self) -> None:
        """Clear all logs."""
        self._logs.clear()
        self.refresh()

    def get_logs(self) -> list[tuple[str, str, str]]:
        """Get all logs."""
        return self._logs.copy()


class LogRecordHandler:
    """Logging handler that sends records to LogPanel."""

    def __init__(self, log_panel: LogPanel | None = None):
        self._log_panel = log_panel
        self._app = None

    def set_log_panel(self, log_panel: LogPanel) -> None:
        """Set the log panel to write to."""
        self._log_panel = log_panel

    def set_app(self, app) -> None:
        """Set the app for posting messages."""
        self._app = app

    def emit(self, record: LogRecord) -> None:
        """Emit a log record to the panel."""
        if self._log_panel is None:
            return

        import datetime

        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        level = record.levelname
        message = record.getMessage()

        if record.exc_info:
            message += f"\n{record.exc_text}" if record.exc_text else ""

        self._log_panel.add_log(level, message, timestamp)