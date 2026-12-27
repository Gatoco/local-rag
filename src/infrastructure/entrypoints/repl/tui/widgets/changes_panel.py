"""Changes panel widget for displaying code changes."""

from typing import Callable

from textual.containers import VerticalScroll
from textual.message import Message
from textual.widgets import Static


class ChangesPanelToggled(Message):
    """Message posted when changes panel visibility changes."""

    def __init__(self, visible: bool) -> None:
        super().__init__()
        self.visible = visible


class ChangesPanel(VerticalScroll):
    """Side panel for displaying code changes."""

    CSS_CLASS = "changes-panel"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._changes: list = []
        self._expanded_files: set[str] = set()
        self._on_toggle: Callable[[bool], None] | None = None
        self._visible = True

    def set_toggle_callback(self, callback: Callable[[bool], None]) -> None:
        """Set callback for visibility changes."""
        self._on_toggle = callback

    def set_changes(self, changes: list) -> None:
        """Set changes to display."""
        self._changes = changes
        self._expanded_files.clear()
        self._render_changes()

    def add_change(self, change) -> None:
        """Add a single change."""
        self._changes.append(change)
        self._render_changes()

    def clear_changes(self) -> None:
        """Clear all changes."""
        self._changes.clear()
        self._expanded_files.clear()
        self._render_changes()

    def toggle_file(self, file_path: str) -> None:
        """Toggle expanded state of a file."""
        if file_path in self._expanded_files:
            self._expanded_files.discard(file_path)
        else:
            self._expanded_files.add(file_path)
        self._render_changes()

    def _render_changes(self) -> None:
        """Render all changes."""
        if not self._changes:
            self.update(self._render_empty())
            return

        lines = []
        for change in self._changes:
            file_path = change.file_path
            is_expanded = file_path in self._expanded_files

            lines.append(f"[cyan]📄 {file_path}[/cyan]")
            if is_expanded:
                for line in change.new_lines:
                    lines.append(f"  [green]+[/green] {line}")
                for line in change.removed_lines:
                    lines.append(f"  [red]-[/red] {line}")
            else:
                added = len(change.new_lines)
                removed = len(change.removed_lines)
                if added or removed:
                    lines.append(f"    [dim]+{added} -{removed}[/dim]")

        self.update("\n".join(lines) if lines else self._render_empty())

    def _render_empty(self) -> str:
        """Render empty state."""
        return "[dim]No changes detected.[/dim]\n\n[dim]Code changes in AI responses will appear here.[/dim]"

    def render(self) -> str:
        """Render the panel."""
        if not self._changes:
            return self._render_empty()
        lines = []
        for change in self._changes:
            file_path = change.file_path
            is_expanded = file_path in self._expanded_files
            lines.append(f"[cyan]📄 {file_path}[/cyan]")
            if is_expanded:
                for line in change.new_lines:
                    lines.append(f"  [green]+[/green] {line}")
                for line in change.removed_lines:
                    lines.append(f"  [red]-[/red] {line}")
            else:
                added = len(change.new_lines)
                removed = len(change.removed_lines)
                if added or removed:
                    lines.append(f"    [dim]+{added} -{removed}[/dim]")
        return "\n".join(lines) if lines else self._render_empty()