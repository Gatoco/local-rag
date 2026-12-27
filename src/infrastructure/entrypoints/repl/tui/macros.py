"""Macros system - text shortcuts for the TUI."""

import json
from pathlib import Path
from typing import Any


class MacroManager:
    """Manages user-defined text macros (snippets)."""

    DEFAULT_MACROS: dict[str, str] = {
        "/explain": "Please explain this code in detail, line by line:",
        "/review": "Please review this code and suggest improvements:",
        "/test": "Generate unit tests for the following code:",
        "/doc": "Generate documentation (docstrings) for this code:",
        "/fix": "Find and fix the bug in this code:",
        "/optimize": "Optimize this code for better performance:",
        "/translate": "Translate this code from {from_lang} to {to_lang}:",
        "/refactor": "Refactor this code to be cleaner and more maintainable:",
        "/commit": "Generate a git commit message for the staged changes:",
        "/pr": "Generate a pull request description for these changes:",
    }

    def __init__(self, storage_path: Path | None = None):
        self.storage_path = storage_path or (
            Path.home() / ".local" / "share" / "local-rag" / "macros.json"
        )
        self._macros: dict[str, str] = {}
        self.load()

    def load(self) -> None:
        """Load macros from disk, fall back to defaults."""
        if self.storage_path.exists():
            try:
                with open(self.storage_path, encoding="utf-8") as f:
                    self._macros = json.load(f)
            except (json.JSONDecodeError, ValueError):
                self._macros = dict(self.DEFAULT_MACROS)
            except Exception:
                self._macros = dict(self.DEFAULT_MACROS)
        else:
            self._macros = dict(self.DEFAULT_MACROS)
            self.save()

    def save(self) -> None:
        """Persist macros to disk."""
        try:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.storage_path, "w", encoding="utf-8") as f:
                json.dump(self._macros, f, indent=2, ensure_ascii=False)
        except (OSError, IOError):
            pass
        except Exception:
            pass

    def get(self, name: str) -> str | None:
        """Get a macro by name (e.g. '/explain' or 'explain')."""
        name = name if name.startswith("/") else f"/{name}"
        return self._macros.get(name)

    def set(self, name: str, value: str) -> None:
        """Set a macro. Overwrites if exists."""
        name = name if name.startswith("/") else f"/{name}"
        self._macros[name] = value
        self.save()

    def delete(self, name: str) -> bool:
        """Delete a macro. Returns True if it existed."""
        name = name if name.startswith("/") else f"/{name}"
        if name in self._macros:
            del self._macros[name]
            self.save()
            return True
        return False

    def list_all(self) -> dict[str, str]:
        """Return all macros (built-in + user)."""
        return dict(self._macros)

    def reset_defaults(self) -> None:
        """Reset to default macros."""
        self._macros = dict(self.DEFAULT_MACROS)
        self.save()


_global_manager: MacroManager | None = None


def get_macro_manager() -> MacroManager:
    """Get the global MacroManager instance."""
    global _global_manager
    if _global_manager is None:
        _global_manager = MacroManager()
    return _global_manager
