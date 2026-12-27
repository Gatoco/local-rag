"""Session logging system - writes logs per session with timestamps."""

import logging
from datetime import datetime
from pathlib import Path
from typing import Any

LOG_DIR = Path.home() / ".local" / "share" / "local-rag" / "logs"

_logger: logging.Logger | None = None
_session_start: datetime | None = None
_session_log_file: Path | None = None
_session_actions: list[dict[str, Any]] = []


def setup_logging() -> logging.Logger:
    """Initialize the logging system for this session.

    Returns:
        The configured logger
    """
    global _logger, _session_start, _session_log_file

    LOG_DIR.mkdir(parents=True, exist_ok=True)

    _session_start = datetime.now()
    timestamp = _session_start.strftime("%Y%m%d_%H%M%S")
    _session_log_file = LOG_DIR / f"session_{timestamp}.log"

    logger = logging.getLogger("localrag.session")
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()

    file_handler = logging.FileHandler(_session_log_file, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_formatter = logging.Formatter(
        "%(asctime)s.%(msecs)03d [%(levelname)-7s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    file_handler.setFormatter(file_formatter)
    logger.addHandler(file_handler)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_formatter = logging.Formatter("[%(levelname)s] %(message)s")
    console_handler.setFormatter(console_formatter)
    logger.addHandler(console_handler)

    logger.info("=" * 60)
    logger.info(f"SESSION START - {_session_start.isoformat()}")
    logger.info(f"Log file: {_session_log_file}")
    logger.info("=" * 60)

    _session_actions.clear()

    _logger = logger
    return logger


def get_logger() -> logging.Logger:
    """Get the session logger, initializing if needed."""
    global _logger
    if _logger is None:
        _logger = setup_logging()
    return _logger


def get_session_log_file() -> Path | None:
    """Get the current session log file path."""
    return _session_log_file


def log_user_message(role: str, content: str, **metadata: Any) -> None:
    """Log a user or assistant message."""
    logger = get_logger()
    preview = content[:100] + "..." if len(content) > 100 else content
    preview = preview.replace("\n", " ")

    extras = " ".join(f"{k}={v}" for k, v in metadata.items() if v is not None)
    logger.info(f"[{role.upper()}] {preview}" + (f" | {extras}" if extras else ""))

    _session_actions.append({
        "type": "message",
        "role": role,
        "content_preview": preview,
        "timestamp": datetime.now().isoformat(),
        **metadata,
    })


def log_command(command: str, **metadata: Any) -> None:
    """Log a slash command execution."""
    logger = get_logger()
    logger.info(f"[COMMAND] {command}" + " ".join(f" {k}={v}" for k, v in metadata.items()))

    _session_actions.append({
        "type": "command",
        "command": command,
        "timestamp": datetime.now().isoformat(),
        **metadata,
    })


def log_event(event: str, **metadata: Any) -> None:
    """Log a generic event."""
    logger = get_logger()
    extras = " ".join(f"{k}={v}" for k, v in metadata.items())
    logger.info(f"[EVENT] {event}" + (f" | {extras}" if extras else ""))
    _session_actions.append({
        "type": "event",
        "event": event,
        "timestamp": datetime.now().isoformat(),
        **metadata,
    })


def log_error(error: str, **metadata: Any) -> None:
    """Log an error."""
    logger = get_logger()
    logger.error(f"[ERROR] {error}" + " ".join(f" {k}={v}" for k, v in metadata.items()))

    _session_actions.append({
        "type": "error",
        "error": error,
        "timestamp": datetime.now().isoformat(),
        **metadata,
    })


def finalize_session(reason: str = "user_exit") -> Path | None:
    """Finalize the session and write summary.

    Returns:
        Path to the summary file
    """
    global _logger, _session_start, _session_log_file

    if _logger is None or _session_start is None:
        return None

    end_time = datetime.now()
    duration = end_time - _session_start

    _logger.info("=" * 60)
    _logger.info(f"SESSION END - {end_time.isoformat()}")
    _logger.info(f"Duration: {duration}")
    _logger.info(f"Reason: {reason}")
    _logger.info(f"Total actions: {len(_session_actions)}")
    _logger.info("=" * 60)

    summary_path = LOG_DIR / f"summary_{end_time.strftime('%Y%m%d_%H%M%S')}.txt"
    try:
        with open(summary_path, "w", encoding="utf-8") as f:
            f.write("LOCAL-RAG SESSION SUMMARY\n")
            f.write(f"{'=' * 60}\n\n")
            f.write(f"Started:  {_session_start.isoformat()}\n")
            f.write(f"Ended:    {end_time.isoformat()}\n")
            f.write(f"Duration: {duration}\n")
            f.write(f"Reason:   {reason}\n")
            f.write(f"Log file: {_session_log_file}\n")
            f.write(f"Total actions: {len(_session_actions)}\n\n")
            f.write("ACTIONS LOG\n")
            f.write(f"{'-' * 60}\n")

            for action in _session_actions:
                ts = action.get("timestamp", "?")
                action_type = action.get("type", "?")

                if action_type == "message":
                    role = action.get("role", "?")
                    content = action.get("content_preview", "")
                    f.write(f"[{ts}] MESSAGE ({role}): {content}\n")
                elif action_type == "command":
                    cmd = action.get("command", "?")
                    f.write(f"[{ts}] COMMAND: {cmd}\n")
                elif action_type == "event":
                    event = action.get("event", "?")
                    f.write(f"[{ts}] EVENT: {event}\n")
                elif action_type == "error":
                    error = action.get("error", "?")
                    f.write(f"[{ts}] ERROR: {error}\n")

            f.write(f"\n{'=' * 60}\n")
            f.write("End of session log\n")
    except (OSError, IOError) as e:
        _logger.error(f"Failed to write summary (I/O error): {e}")
    except Exception as e:
        _logger.error(f"Failed to write summary: {e}")

    _logger = None
    _session_start = None
    _session_log_file = None
    _session_actions.clear()

    return summary_path
