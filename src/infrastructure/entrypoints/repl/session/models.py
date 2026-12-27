"""Session models for chat persistence."""

import uuid
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field


class CodeChange(BaseModel):
    """A code change entry (file with added/removed lines)."""

    file_path: str
    new_lines: list[str] = Field(default_factory=list)
    removed_lines: list[str] = Field(default_factory=list)
    is_expanded: bool = False

    def to_dict(self) -> dict:
        return self.model_dump()

    @classmethod
    def from_dict(cls, data: dict) -> "CodeChange":
        return cls.model_validate(data)


class Message(BaseModel):
    """A single chat message."""

    role: Literal["user", "assistant", "system"]
    content: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    sources: list[str] | None = None
    model: str | None = None
    provider: str | None = None
    latency_ms: int | None = None
    changes: list[CodeChange] | None = None

    def to_dict(self) -> dict:
        return self.model_dump(mode="json")

    @classmethod
    def from_dict(cls, data: dict) -> "Message":
        return cls.model_validate(data)


class SessionState(BaseModel):
    """Session state (mode, provider, etc.)."""

    mode: str = "cloud"
    provider: str = "minimax"
    model: str = "MiniMax-M2.7"
    rag_enabled: bool = True
    rag_top_k: int = 5
    local_model: str = "none"
    docs_count: int = 0
    theme: str = "dark"
    work_mode: str = "plan"
    input_tokens: int = 0
    output_tokens: int = 0


class Session(BaseModel):
    """Complete chat session."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    messages: list[Message] = Field(default_factory=list)
    state: SessionState = Field(default_factory=SessionState)
    theme: str = "dark"

    def to_dict(self) -> dict:
        """Convert to dict for JSON serialization."""
        return self.model_dump(mode="json")

    @classmethod
    def from_dict(cls, data: dict) -> "Session":
        """Create from dict."""
        return cls.model_validate(data)

    def add_message(self, role: str, content: str, **kwargs) -> Message:
        """Add a message to the session."""
        msg = Message(role=role, content=content, **kwargs)
        self.messages.append(msg)
        self.updated_at = datetime.now(UTC)
        return msg
