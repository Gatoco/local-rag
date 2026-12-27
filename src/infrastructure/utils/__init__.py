"""
Utilidades para el sistema RAG.

Módulos disponibles:
- logging_config: Configuración de logging estructurado
"""

from src.infrastructure.utils.logging_config import get_logger, setup_logging

__all__ = [
    "setup_logging",
    "get_logger",
]
