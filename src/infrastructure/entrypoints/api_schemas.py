"""
Schemas Pydantic para la API REST del sistema RAG.

Estos schemas definen la estructura de requests y responses de los endpoints FastAPI.
"""

from datetime import datetime
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator


class APIException(HTTPException):
    """
    Excepción custom para errores de API con formato consistente.

    Args:
        error: Tipo/categoría de error
        message: Mensaje descriptivo para el usuario
        detail: Detalles técnicos adicionales
        status_code: Código HTTP (default 500)
    """

    def __init__(
        self,
        error: str,
        message: str,
        detail: str | None = None,
        status_code: int = 500,
    ):
        super().__init__(
            status_code=status_code,
            detail={
                "error": error,
                "message": message,
                "detail": detail,
            },
        )


# ═══════════════════════════════════════════════════════════════════════════
# REQUEST SCHEMAS
# ═══════════════════════════════════════════════════════════════════════════


# Providers permitidos (anti open-proxy / SSRF)
_ALLOWED_PROVIDERS = {"openai", "anthropic", "google", "groq", "minimax", "deepseek", "lmstudio"}


class QueryRequest(BaseModel):
    """
    Request para consultar el sistema RAG.

    Attributes:
        question: La pregunta del usuario
        top_k: Número de documentos a recuperar (default: 4)
        max_tokens: Máximo de tokens en la respuesta (default: 512)
        stream: Si True, retorna respuesta en streaming (default: False)
        provider: Proveedor cloud
            (openai, anthropic, google, groq, minimax, deepseek, lmstudio). None = local
        model: Modelo específico del provider (None = usa default)

    Note:
        El campo ``api_key`` fue removido por seguridad (open-proxy CVE).
        Las API keys solo se leen desde variables de entorno del servidor.

    Example:
        {
            "question": "¿Qué es el cálculo diferencial?",
            "top_k": 4,
            "max_tokens": 512,
            "stream": false,
            "provider": "openai",
            "model": "gpt-4o-mini"
        }
    """

    question: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="La pregunta del usuario",
        examples=["¿Qué es el cálculo diferencial?"],
    )
    top_k: int = Field(
        default=4, ge=1, le=20, description="Número de documentos a recuperar", examples=[4]
    )
    max_tokens: int = Field(
        default=512, ge=1, le=4096, description="Máximo de tokens en la respuesta", examples=[512]
    )
    stream: bool = Field(
        default=False, description="Si True, retorna respuesta en streaming", examples=[False]
    )
    provider: str | None = Field(
        default=None,
        description=(
            "Proveedor cloud (openai, anthropic, google, groq, minimax, deepseek, lmstudio). "
            "None = local"
        ),
        examples=[None, "openai", "minimax"],
    )
    model: str | None = Field(
        default=None,
        description="Modelo específico del provider. None = usa default",
        examples=[None, "gpt-4o-mini", "MiniMax-M2.7-8k"],
    )

    @field_validator("question")
    @classmethod
    def validate_question_not_empty(cls, v: str) -> str:
        """Valida que la pregunta no esté vacía."""
        if not v.strip():
            raise ValueError("La pregunta no puede estar vacía")
        return v.strip()

    @field_validator("provider")
    @classmethod
    def validate_provider(cls, v: str | None) -> str | None:
        """Valida que el provider esté en la allowlist (anti SSRF/open-proxy)."""
        if v is None:
            return v
        v_lower = v.lower().strip()
        if v_lower not in _ALLOWED_PROVIDERS:
            raise ValueError(
                f"Provider '{v}' no soportado. Permitidos: {sorted(_ALLOWED_PROVIDERS)}"
            )
        return v_lower

    @field_validator("model")
    @classmethod
    def validate_model(cls, v: str | None) -> str | None:
        """Valida que el model no contenga metacaracteres sospechosos."""
        if v is None:
            return v
        if len(v) > 128:
            raise ValueError("model demasiado largo (max 128 chars)")
        # Rechazar path traversal / shell metachars en model
        forbidden = {"..", "/", "\\", ";", "|", "&", "$", "`", "\n", "\r"}
        if any(ch in v for ch in forbidden):
            raise ValueError("model contiene caracteres no permitidos")
        return v


class IngestFileRequest(BaseModel):
    """
    Request para ingerir un archivo individual.

    Attributes:
        file_path: Ruta relativa al archivo (debe estar dentro de DOCS_PATH)
        force: Si True, re-ingesta incluso si ya existe (default: False)

    Note:
        Por seguridad, la ruta (tras ``resolve()``) debe estar dentro de
        ``DOCS_PATH``. Symlinks que escapen del base dir son rechazados.

    Example:
        {
            "file_path": "./docs_to_ingest/matematicas.pdf",
            "force": false
        }
    """

    file_path: str = Field(
        ...,
        min_length=1,
        max_length=512,
        description="Ruta al archivo a ingerir (debe estar dentro de DOCS_PATH)",
        examples=["./docs_to_ingest/matematicas.pdf"],
    )
    force: bool = Field(
        default=False, description="Si True, re-ingesta incluso si ya existe", examples=[False]
    )


class IngestDirectoryRequest(BaseModel):
    """
    Request para ingerir un directorio completo.

    Attributes:
        dir_path: Ruta relativa al directorio (debe estar dentro de DOCS_PATH)
        recursive: Si True, busca recursivamente en subdirectorios (default: True)
        force: Si True, re-ingesta incluso si ya existe (default: False)

    Note:
        Por seguridad, la ruta (tras ``resolve()``) debe estar dentro de
        ``DOCS_PATH``. Symlinks que escapen del base dir son rechazados.

    Example:
        {
            "dir_path": "./docs_to_ingest",
            "recursive": true,
            "force": false
        }
    """

    dir_path: str = Field(
        ...,
        min_length=1,
        max_length=512,
        description="Ruta al directorio a ingerir (debe estar dentro de DOCS_PATH)",
        examples=["./docs_to_ingest"],
    )
    recursive: bool = Field(
        default=True, description="Búsqueda recursiva en subdirectorios", examples=[True]
    )
    force: bool = Field(
        default=False, description="Si True, re-ingesta incluso si ya existe", examples=[False]
    )


class DeleteDocumentRequest(BaseModel):
    """
    Request para eliminar un documento del índice.

    Attributes:
        document_id: ID del documento a eliminar

    Example:
        {
            "document_id": "chunk_001"
        }
    """

    document_id: str = Field(
        ..., min_length=1, max_length=256, description="ID del documento a eliminar", examples=["chunk_001"]
    )


# ═══════════════════════════════════════════════════════════════════════════
# RESPONSE SCHEMAS
# ═══════════════════════════════════════════════════════════════════════════


class SourceDocument(BaseModel):
    """
    Documento fuente utilizado en una respuesta.

    Attributes:
        content: Contenido del documento
        metadata: Metadatos del documento (fuente, página, etc.)
        id: ID único del documento
        score: Score de similitud (si está disponible)

    Example:
        {
            "content": "El cálulo diferencial estudia las tasas de cambio...",
            "metadata": {"source": "matematicas.pdf", "page": 1},
            "id": "chunk_001",
            "score": 0.85
        }
    """

    model_config = ConfigDict(from_attributes=True)

    content: str = Field(..., description="Contenido del documento")
    metadata: dict[str, Any] = Field(default_factory=dict, description="Metadatos")
    id: str | None = Field(default=None, description="ID único")
    score: float | None = Field(default=None, description="Score de similitud")


class QueryResponse(BaseModel):
    """
    Response de una consulta RAG exitosa.

    Attributes:
        answer: La respuesta generada por el LLM
        sources: Lista de documentos fuente utilizados
        question: La pregunta original (eco)
        timestamp: Fecha y hora de la consulta
        latency_ms: Latencia de la consulta en milisegundos
        model: Nombre del modelo utilizado

    Example:
        {
            "answer": "El cálculo diferencial estudia las tasas de cambio instantáneo...",
            "sources": [
                {
                    "content": "El cálculo diferencial estudia...",
                    "metadata": {"source": "matematicas.pdf"},
                    "id": "chunk_001"
                }
            ],
            "question": "¿Qué es el cálculo diferencial?",
            "timestamp": "2026-03-25T10:30:45.123456",
            "latency_ms": 2345.67,
            "model": "mistral-7b-instruct-v0.3.Q4_K_M.gguf"
        }
    """

    answer: str = Field(..., description="La respuesta generada por el LLM")
    sources: list[SourceDocument] = Field(default_factory=list, description="Documentos fuente")
    question: str = Field(..., description="La pregunta original")
    timestamp: datetime = Field(default_factory=datetime.now, description="Fecha y hora")
    latency_ms: float = Field(default=0.0, description="Latencia en milisegundos")
    model: str = Field(default="unknown", description="Nombre del modelo")


class QueryError(BaseModel):
    """
    Response de error en consulta.

    Attributes:
        error: Tipo de error
        message: Mensaje descriptivo
        detail: Detalles adicionales (opcional)

    Example:
        {
            "error": "QueryError",
            "message": "No se encontraron documentos relevantes",
            "detail": "La consulta no retornó resultados con score > 0.5"
        }
    """

    error: str = Field(..., description="Tipo de error")
    message: str = Field(..., description="Mensaje descriptivo")
    detail: str | None = Field(default=None, description="Detalles adicionales")


class IngestResponse(BaseModel):
    """
    Response de ingestión exitosa.

    Attributes:
        status: Estado de la operación ("success")
        message: Mensaje descriptivo
        file_path: Ruta del archivo ingerido
        chunks_count: Número de fragmentos generados
        timestamp: Fecha y hora de la ingestión

    Example:
        {
            "status": "success",
            "message": "Documento ingerido correctamente",
            "file_path": "./docs_to_ingest/matematicas.pdf",
            "chunks_count": 125,
            "timestamp": "2026-03-25T10:30:45.123456"
        }
    """

    status: str = Field(..., description="Estado de la operación")
    message: str = Field(..., description="Mensaje descriptivo")
    file_path: str | None = Field(default=None, description="Ruta del archivo")
    dir_path: str | None = Field(default=None, description="Ruta del directorio")
    chunks_count: int = Field(default=0, description="Número de fragmentos")
    timestamp: datetime = Field(default_factory=datetime.now, description="Fecha y hora")


class HealthResponse(BaseModel):
    """
    Response de health check (público — sin internals).

    Attributes:
        status: Estado del sistema ("healthy", "degraded", "unhealthy")
        version: Versión de la aplicación
        timestamp: Fecha y hora del check

    Example:
        {
            "status": "healthy",
            "version": "1.0.0",
            "timestamp": "2026-03-25T10:30:45.123456"
        }
    """

    status: str = Field(..., description="Estado del sistema")
    version: str = Field(default="1.0.0", description="Versión de la aplicación")
    timestamp: datetime = Field(default_factory=datetime.now, description="Fecha y hora")


class HealthDetailResponse(HealthResponse):
    """Response de health check detallado (requiere admin)."""

    model: str = Field(default="unknown", description="Modelo LLM cargado")
    embedding_model: str = Field(default="unknown", description="Modelo de embeddings")
    documents_count: int = Field(default=0, description="Documentos en el índice")
    chromadb_status: str = Field(default="unknown", description="Estado de ChromaDB")


class MetricsResponse(BaseModel):
    """
    Response con métricas del sistema (requiere admin).

    Attributes:
        total_queries: Total de consultas realizadas
        total_documents: Total de documentos indexados
        avg_latency_ms: Latencia promedio en ms
        cache_hit_rate: Porcentaje de hits en caché (si aplica)
        uptime_seconds: Tiempo de actividad en segundos

    Example:
        {
            "total_queries": 150,
            "total_documents": 4843,
            "avg_latency_ms": 2345.67,
            "cache_hit_rate": 0.0,
            "uptime_seconds": 3600
        }
    """

    total_queries: int = Field(default=0, description="Total de consultas")
    total_documents: int = Field(default=0, description="Documentos indexados")
    avg_latency_ms: float = Field(default=0.0, description="Latencia promedio")
    cache_hit_rate: float = Field(default=0.0, description="Cache hit rate")
    uptime_seconds: float = Field(default=0.0, description="Tiempo de actividad")


class DeleteResponse(BaseModel):
    """
    Response de eliminación de documento.

    Attributes:
        status: Estado de la operación
        message: Mensaje descriptivo
        document_id: ID del documento eliminado

    Example:
        {
            "status": "success",
            "message": "Documento eliminado correctamente",
            "document_id": "chunk_001"
        }
    """

    status: str = Field(..., description="Estado de la operación")
    message: str = Field(..., description="Mensaje descriptivo")
    document_id: str = Field(..., description="ID del documento eliminado")


class ListDocumentsResponse(BaseModel):
    """
    Response de listado de documentos (requiere admin).

    Attributes:
        total: Número total de documentos
        documents: Lista de documentos (IDs y metadata básica)
        limit: Límite aplicado
        offset: Offset aplicado

    Example:
        {
            "total": 4843,
            "documents": [
                {"id": "chunk_001", "source": "matematicas.pdf", "page": 1},
                {"id": "chunk_002", "source": "matematicas.pdf", "page": 2}
            ],
            "limit": 20,
            "offset": 0
        }
    """

    total: int = Field(..., description="Total de documentos")
    documents: list[SourceDocument] = Field(
        default_factory=list, description="Lista de documentos"
    )
    limit: int = Field(default=20, description="Límite aplicado")
    offset: int = Field(default=0, description="Offset aplicado")