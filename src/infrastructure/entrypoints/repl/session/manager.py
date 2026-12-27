"""Session manager for chat persistence - OpenCode-like behavior."""

import json
from datetime import UTC, datetime
from pathlib import Path

from .models import Message, Session, SessionState


class SessionManager:
    """
    Manages session persistence like OpenCode.

    Sessions are saved to:
    - current.json (active session, saved after each message)
    - sessions/YYYY-MM-DD_HHMMSS.json (archived sessions)
    """

    SESSION_DIR = Path.home() / ".local" / "share" / "local-rag" / "sessions"
    CURRENT_SESSION = "current.json"
    SESSION_INDEX = "index.json"

    def __init__(self):
        self.session: Session = self._load_or_create()
        self._ensure_dir()

    def _ensure_dir(self) -> None:
        """Ensure session directory exists."""
        self.SESSION_DIR.mkdir(parents=True, exist_ok=True)

    def _load_or_create(self) -> Session:
        """Load existing session or create new."""
        current_path = self.SESSION_DIR / self.CURRENT_SESSION
        if current_path.exists():
            try:
                data = json.loads(current_path.read_text())
                return Session.from_dict(data)
            except (json.JSONDecodeError, Exception):
                pass
        return Session()

    def save(self) -> None:
        """Save current session to disk."""
        self.session.updated_at = datetime.now(UTC)
        current_path = self.SESSION_DIR / self.CURRENT_SESSION
        current_path.write_text(json.dumps(self.session.to_dict(), indent=2))

    def save_state(self) -> None:
        """Save only state (lighter operation)."""
        self.save()

    def archive_current(self) -> None:
        """Archive current session with timestamp."""
        timestamp = datetime.now(UTC).strftime("%Y-%m-%d_%H%M%S")
        archive_name = f"{timestamp}.json"
        current_path = self.SESSION_DIR / self.CURRENT_SESSION
        archive_path = self.SESSION_DIR / archive_name

        if current_path.exists():
            current_path.rename(archive_path)
            self._update_index(archive_path.name)

    def _update_index(self, archive_name: str) -> None:
        """Update session index."""
        index_path = self.SESSION_DIR / self.SESSION_INDEX
        index_data = {}
        if index_path.exists():
            try:
                index_data = json.loads(index_path.read_text())
            except (json.JSONDecodeError, Exception):
                pass

        index_data[archive_name] = {
            "archived_at": datetime.now(UTC).isoformat(),
            "message_count": len(self.session.messages),
            "state": self.session.state.model_dump(),
        }
        index_path.write_text(json.dumps(index_data, indent=2))

    def new_session(self) -> Session:
        """Archive current and create new session."""
        self.archive_current()
        self.session = Session()
        self.save()
        return self.session

    def add_message(self, role: str, content: str, **kwargs) -> Message:
        """Add message and save immediately."""
        msg = self.session.add_message(role=role, content=content, **kwargs)
        self.save()
        return msg

    def update_state(self, **kwargs) -> None:
        """Update session state."""
        for key, value in kwargs.items():
            if hasattr(self.session.state, key):
                setattr(self.session.state, key, value)
        self.save()

    def get_state(self) -> SessionState:
        """Get current session state."""
        return self.session.state

    def get_messages(self) -> list[Message]:
        """Get all messages."""
        return self.session.messages.copy()

    def clear_messages(self) -> None:
        """Clear all messages but keep session."""
        self.session.messages.clear()
        self.save()

    def list_archived_sessions(self) -> list[dict]:
        """List all archived sessions."""
        index_path = self.SESSION_DIR / self.SESSION_INDEX
        if index_path.exists():
            try:
                return json.loads(index_path.read_text())
            except (json.JSONDecodeError, Exception):
                pass
        return []

    def load_archived(self, filename: str) -> Session | None:
        """Load an archived session."""
        path = self.SESSION_DIR / filename
        if path.exists():
            try:
                data = json.loads(path.read_text())
                return Session.from_dict(data)
            except (json.JSONDecodeError, Exception):
                pass
        return None


_global_manager: SessionManager | None = None


def get_session_manager() -> SessionManager:
    """Get global session manager instance."""
    global _global_manager
    if _global_manager is None:
        _global_manager = SessionManager()
    return _global_manager
