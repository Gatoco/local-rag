"""
Centralized configuration module.

Loads .env file ONCE and provides helper functions to get config values.
All other modules should import from this module instead of calling load_dotenv directly.
"""

import os
from pathlib import Path
from dotenv import load_dotenv


_ENV_LOADED = False
_ENV_PATH: Path | None = None


def _get_env_path() -> Path:
    """Get the path to the .env file."""
    global _ENV_PATH
    if _ENV_PATH is None:
        _ENV_PATH = Path(__file__).parent.parent.parent.parent / ".env"
    return _ENV_PATH


def load_config() -> None:
    """
    Load .env file into environment. Called once at module import.
    Safe to call multiple times - only loads the first time.
    """
    global _ENV_LOADED
    if not _ENV_LOADED:
        env_path = _get_env_path()
        if env_path.exists():
            load_dotenv(env_path)
        else:
            load_dotenv()
        _ENV_LOADED = True


def get_config(key: str, default: str | None = None) -> str | None:
    """
    Get a configuration value from environment.

    Args:
        key: Environment variable name
        default: Default value if key not found

    Returns:
        Configuration value or default
    """
    return os.getenv(key, default)


def get_required_config(key: str) -> str:
    """
    Get a required configuration value. Raises if not found.

    Args:
        key: Environment variable name

    Returns:
        Configuration value

    Raises:
        RuntimeError: If key not found in environment
    """
    value = os.getenv(key)
    if value is None:
        raise RuntimeError(f"Required configuration '{key}' not found in environment")
    return value


def get_lm_studio_url() -> str:
    """Get LM Studio URL with default."""
    return get_config("LM_STUDIO_URL", "http://localhost:1234")


def get_embedding_model() -> str:
    """Get embedding model name with default."""
    return get_config("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")


def get_chroma_db_path() -> str:
    """Get ChromaDB persistence path with default."""
    return get_config("CHROMA_DB_PATH", "./chroma_db")


def get_api_key(provider: str) -> str | None:
    """
    Get API key for a provider.

    Args:
        provider: Provider name (minimax, groq, openai, google, deepseek, anthropic)

    Returns:
        API key or None
    """
    config = {
        "minimax": "MINIMAX_API_KEY",
        "groq": "GROQ_API_KEY",
        "openai": "OPENAI_API_KEY",
        "google": "GOOGLE_API_KEY",
        "deepseek": "DEEPSEEK_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
    }
    env_var = config.get(provider)
    if env_var:
        return get_config(env_var)
    return None


load_config()
