"""
FastAPI Adapter - API REST para el sistema RAG.

Proporciona endpoints HTTP para:
- Consultas RAG (con soporte streaming)
- Ingestión de documentos (archivo/directorio)
- Health checks y métricas
- Gestión del índice vectorial

Uso:
    from fastapi import FastAPI
    from src.infrastructure.entrypoints.fastapi_adapter import create_router

    app = FastAPI()
    app.include_router(create_router(rag_service), prefix="/api/v1")
"""

import asyncio
import logging
import os
import threading
import time
from collections.abc import AsyncGenerator
from datetime import datetime
from pathlib import Path

import chromadb
from fastapi import APIRouter, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

from src.application.services.rag_service import RAGService
from src.infrastructure.adapters.cloud_llm_adapter import PROVIDER_CONFIG
from src.infrastructure.entrypoints.api_schemas import (
    APIException,
    DeleteResponse,
    HealthDetailResponse,
    HealthResponse,
    IngestDirectoryRequest,
    IngestFileRequest,
    IngestResponse,
    ListDocumentsResponse,
    MetricsResponse,
    QueryRequest,
    QueryResponse,
    SourceDocument,
)

logger = logging.getLogger(__name__)

START_TIME = datetime.now()
QUERY_COUNT = 0
TOTAL_LATENCY_MS = 0.0
_metrics_lock = threading.Lock()

# Semáforo para limitar streams concurrentes (DoS mitigation)
_stream_semaphore: asyncio.Semaphore | None = None
_MAX_CONCURRENT_STREAMS = int(os.getenv("MAX_CONCURRENT_STREAMS", "10"))


def _get_stream_semaphore() -> asyncio.Semaphore:
    """Lazily create the stream semaphore."""
    global _stream_semaphore
    if _stream_semaphore is None:
        _stream_semaphore = asyncio.Semaphore(_MAX_CONCURRENT_STREAMS)
    return _stream_semaphore


def _get_docs_base() -> Path:
    """Base directory for ingest paths. Ingest is confined to this dir."""
    return Path(os.getenv("DOCS_PATH", "./docs_to_ingest")).resolve()


def _validate_ingest_path(request_path: Path) -> Path:
    """
    Confina la ruta de ingest a DOCS_PATH (anti path-traversal).

    - Resuelve symlinks.
    - Rechaza si la ruta final escapa del base dir.
    - Rechaza symlinks que apuntan fuera del base dir.
    """
    base = _get_docs_base()
    base.mkdir(parents=True, exist_ok=True)
    resolved = request_path.resolve()
    try:
        if not resolved.is_relative_to(base):
            raise HTTPException(
                status_code=403,
                detail=(
                    "Acceso denegado: la ruta está fuera del directorio permitido. "
                    f"Solo se permite ingerir archivos dentro de '{base}'."
                ),
            )
    except AttributeError:
        try:
            resolved.relative_to(base)
        except ValueError as e:
            raise HTTPException(status_code=403, detail="Ruta fuera del directorio permitido") from e
    # Rechazar si es un symlink cuyo target escapa
    if request_path.is_symlink():
        target = request_path.resolve(strict=False)
        if not target.is_relative_to(base):
            raise HTTPException(
                status_code=403,
                detail="Symlink denegado: apunta fuera del directorio permitido.",
            )
    return resolved


def _sanitize_error(e: Exception) -> str:
    """Sanitiza errores para no filtrar internals al cliente."""
    msg = str(e)
    # Quitar paths absolutos
    if "/" in msg or "\\" in msg:
        msg = "internal error"
    # Quitar tokens/keys sospechosos
    for keyword in ("api_key", "token", "password", "secret", "sk-"):
        if keyword in msg.lower():
            msg = "internal error"
            break
    return msg[:200] if msg else "internal error"


def create_router(rag_service: RAGService) -> APIRouter:
    """
    Crea el router FastAPI con todos los endpoints.

    Args:
        rag_service: Instancia del servicio RAG

    Returns:
        Router FastAPI configurado
    """
    router = APIRouter()

    # ═══════════════════════════════════════════════════════════════════════════
    # HEALTH & METRICS
    # ═══════════════════════════════════════════════════════════════════════════

    @router.get("/health", response_model=HealthResponse, tags=["Health"])
    async def health_check():
        """
        Health check público — sin internals (anti information disclosure).

        Retorna solo status y version. Para detalle, usar /health/detail (admin).
        """
        overall_status = "healthy"
        try:
            chromadb_status = "unknown"
            try:
                chroma_client = chromadb.PersistentClient(
                    path=rag_service.doc_store.persist_directory,
                    settings=chromadb.config.Settings(anonymized_telemetry=False),
                )
                chroma_client.peek(limit=1)
                chromadb_status = "healthy"
            except Exception:
                chromadb_status = "unhealthy"

            if chromadb_status == "unhealthy":
                overall_status = "degraded"
        except Exception:
            overall_status = "unhealthy"

        response = HealthResponse(status=overall_status, version="1.0.0")
        if overall_status == "unhealthy":
            return JSONResponse(status_code=503, content=response.model_dump(mode="json"))
        return response

    @router.get("/health/detail", response_model=HealthDetailResponse, tags=["Health"])
    async def health_detail():
        """Health check detallado — incluye modelo, doc count, etc."""
        try:
            model_info = (
                rag_service.chain.llm.model_path
                if hasattr(rag_service.chain, "llm")
                and hasattr(rag_service.chain.llm, "model_path")
                else "unknown"
            )
            embedding_model = "sentence-transformers/all-MiniLM-L6-v2"

            chromadb_status = "unknown"
            doc_count = 0
            try:
                chroma_client = chromadb.PersistentClient(
                    path=rag_service.doc_store.persist_directory,
                    settings=chromadb.config.Settings(anonymized_telemetry=False),
                )
                chroma_client.peek(limit=1)
                chromadb_status = "healthy"
                doc_count = rag_service.get_document_count()
            except Exception:
                chromadb_status = "unhealthy"

            overall_status = "healthy"
            if chromadb_status == "unhealthy":
                overall_status = "degraded"

            return HealthDetailResponse(
                status=overall_status,
                version="1.0.0",
                model=os.path.basename(model_info) if model_info else "unknown",
                embedding_model=embedding_model,
                documents_count=doc_count,
                chromadb_status=chromadb_status,
            )
        except Exception as e:
            logger.error(f"Health detail failed: {e}", exc_info=True)
            return JSONResponse(
                status_code=503,
                content=HealthDetailResponse(
                    status="unhealthy", version="1.0.0"
                ).model_dump(mode="json"),
            )

    @router.get("/metrics", response_model=MetricsResponse, tags=["Health"])
    async def get_metrics():
        """Métricas del sistema."""
        global QUERY_COUNT, TOTAL_LATENCY_MS

        with _metrics_lock:
            current_count = QUERY_COUNT
            current_latency = TOTAL_LATENCY_MS

        avg_latency = current_latency / current_count if current_count > 0 else 0.0
        uptime = (datetime.now() - START_TIME).total_seconds()

        try:
            doc_count = rag_service.get_document_count()
        except Exception:
            doc_count = 0

        return MetricsResponse(
            total_queries=current_count,
            total_documents=doc_count,
            avg_latency_ms=round(avg_latency, 2),
            cache_hit_rate=0.0,
            uptime_seconds=round(uptime, 2),
        )

    # ═══════════════════════════════════════════════════════════════════════════
    # QUERY ENDPOINTS
    # ═══════════════════════════════════════════════════════════════════════════

    @router.post("/query", response_model=QueryResponse, tags=["Query"])
    async def query(request: QueryRequest):
        """
        Ejecuta una consulta RAG.

        Note:
            Las API keys solo se leen desde variables de entorno del servidor.
            El campo ``api_key`` fue removido por seguridad (open-proxy CVE).
        """
        global QUERY_COUNT, TOTAL_LATENCY_MS

        start_time = time.time()
        logger.info(f"Query received: {request.question[:100]}...")

        try:
            if request.top_k and request.top_k != rag_service.top_k:
                rag_service.update_top_k(request.top_k)

            # Ejecutar en thread pool para no bloquear el event loop
            result = await asyncio.to_thread(
                rag_service.ask,
                question=request.question,
                provider=request.provider,
                model=request.model,
                max_tokens=request.max_tokens,
            )

            latency_ms = (time.time() - start_time) * 1000
            with _metrics_lock:
                QUERY_COUNT += 1
                TOTAL_LATENCY_MS += latency_ms

            sources = []
            for doc in result.get("source_documents", []):
                if hasattr(doc, "page_content"):
                    sources.append(
                        SourceDocument(
                            content=doc.page_content,
                            metadata=doc.metadata,
                            id=getattr(doc, "id", None),
                        )
                    )
                elif isinstance(doc, dict):
                    sources.append(
                        SourceDocument(
                            content=doc.get("page_content", ""),
                            metadata=doc.get("metadata", {}),
                            id=doc.get("id"),
                        )
                    )

            model_name = request.provider or "local"
            if request.model:
                model_name = f"{request.provider}/{request.model}"

            logger.info(f"Query completed in {latency_ms:.2f}ms with {len(sources)} sources")

            return QueryResponse(
                answer=result.get("answer", ""),
                sources=sources,
                question=request.question,
                latency_ms=round(latency_ms, 2),
                model=model_name,
            )

        except Exception as e:
            logger.error(f"Query failed: {e}", exc_info=True)
            raise APIException(
                error="query_error",
                message="Error executing query",
                detail=_sanitize_error(e),
            ) from e

    @router.post("/query/stream", tags=["Query"])
    async def query_stream(request: QueryRequest):
        """
        Ejecuta una consulta RAG con streaming de tokens.

        Limitado a MAX_CONCURRENT_STREAMS streams concurrentes (DoS mitigation).
        """
        logger.info(f"Stream query received: {request.question[:100]}...")

        try:
            return StreamingResponse(
                stream_generator(
                    rag_service=rag_service,
                    question=request.question,
                    provider=request.provider,
                    max_tokens=request.max_tokens,
                ),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "X-Accel-Buffering": "no",
                },
            )

        except Exception as e:
            logger.error(f"Stream query failed: {e}", exc_info=True)
            raise APIException(
                error="stream_error",
                message="Error in stream query",
                detail=_sanitize_error(e),
            ) from e

    async def _stream_answer(answer: str) -> AsyncGenerator[str, None]:
        """Stream a fully-generated answer token-by-token (fallback for non-streaming LLMs)."""
        import json
        words = answer.split()
        for i, word in enumerate(words):
            if i < len(words) - 1:
                yield f"data: {json.dumps({'token': word + ' '})}\n\n"
            else:
                yield f"data: {json.dumps({'token': word})}\n\n"
        yield "data: [DONE]\n\n"

    async def stream_generator(
        rag_service, question: str, provider: str | None = None, max_tokens: int | None = None
    ) -> AsyncGenerator[str, None]:
        """
        Generador para streaming de tokens via RAGService.ask_stream().

        Usa un semáforo para limitar streams concurrentes (DoS mitigation).
        Ejecuta el generador síncrono en un thread para no bloquear el event loop.
        """
        import json

        sem = _get_stream_semaphore()
        acquired = False
        try:
            # Acquirir semáforo con timeout
            try:
                await asyncio.wait_for(sem.acquire(), timeout=30.0)
                acquired = True
            except asyncio.TimeoutError:
                yield f'data: {json.dumps({"error": "Too many concurrent streams"})}\n\n'
                return

            # Ejecutar generador síncrono en thread pool
            import queue
            import threading as _t
            q: queue.Queue = queue.Queue()
            SENTINEL = object()

            def _producer():
                try:
                    for token in rag_service.ask_stream(
                        question, provider=provider, max_tokens=max_tokens
                    ):
                        q.put(token)
                except Exception as e:
                    q.put(e)
                finally:
                    q.put(SENTINEL)

            thread = _t.Thread(target=_producer, daemon=True)
            thread.start()

            while True:
                try:
                    item = await asyncio.to_thread(q.get, timeout=300.0)
                except Exception:
                    yield f'data: {json.dumps({"error": "Stream timeout"})}\n\n'
                    break
                if item is SENTINEL:
                    yield "data: [DONE]\n\n"
                    break
                if isinstance(item, Exception):
                    logger.error(f"Stream error: {item}")
                    yield f'data: {json.dumps({"error": "Stream interrupted"})}\n\n'
                    break
                yield f"data: {json.dumps({'token': item})}\n\n"
        finally:
            if acquired:
                sem.release()

    # ═══════════════════════════════════════════════════════════════════════════
    # INGESTION ENDPOINTS
    # ═══════════════════════════════════════════════════════════════════════════

    @router.post("/ingest/file", response_model=IngestResponse, tags=["Ingestion"])
    async def ingest_file(
        request: IngestFileRequest,
    ):
        """
        Ingiere un archivo individual al índice vectorial.

        La ruta (tras resolve) debe estar dentro de DOCS_PATH (anti path-traversal).
        """
        logger.info(f"Ingest file request: {request.file_path}")

        try:
            request_path = _validate_ingest_path(Path(request.file_path).resolve())
            if not request_path.is_file():
                raise HTTPException(
                    status_code=404, detail="Archivo no encontrado"
                )

            # Ejecutar ingestión
            chunks_count = rag_service.ingest_document(str(request_path))

            logger.info(f"File ingested successfully: {request.file_path}")

            return IngestResponse(
                status="success",
                message="Documento ingerido correctamente",
                file_path=str(request_path),
                chunks_count=chunks_count,
            )

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Ingest file failed: {e}", exc_info=True)
            raise APIException(
                error="ingest_error",
                message="Error ingesting file",
                detail=_sanitize_error(e),
            ) from e

    @router.post("/ingest/directory", response_model=IngestResponse, tags=["Ingestion"])
    async def ingest_directory(
        request: IngestDirectoryRequest,
    ):
        """
        Ingiere todos los documentos de un directorio.

        La ruta (tras resolve) debe estar dentro de DOCS_PATH (anti path-traversal).
        """
        logger.info(f"Ingest directory request: {request.dir_path}")

        try:
            request_path = _validate_ingest_path(Path(request.dir_path).resolve())
            if not request_path.is_dir():
                raise HTTPException(
                    status_code=404, detail="Directorio no encontrado"
                )

            # Ejecutar ingestión
            chunks_count = rag_service.ingest_directory(str(request_path))

            logger.info(f"Directory ingested successfully: {request.dir_path}")

            return IngestResponse(
                status="success",
                message="Directorio ingerido correctamente",
                dir_path=request.dir_path,
                chunks_count=chunks_count,
            )

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Ingest directory failed: {e}", exc_info=True)
            raise APIException(
                error="ingest_error",
                message="Error ingesting directory",
                detail=_sanitize_error(e),
            ) from e

    # ═══════════════════════════════════════════════════════════════════════════
    # DOCUMENT MANAGEMENT ENDPOINTS
    # ═══════════════════════════════════════════════════════════════════════════

    @router.get("/documents", response_model=ListDocumentsResponse, tags=["Documents"])
    async def list_documents(
        limit: int = Query(default=20, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
    ):
        """Lista documentos indexados."""
        try:
            result = rag_service.list_documents(limit=limit, offset=offset)
            docs = []
            for doc in result["documents"]:
                docs.append(SourceDocument(
                    id=doc["id"],
                    content="",
                    metadata=doc.get("metadata", {}),
                ))
            return ListDocumentsResponse(
                total=result["total"],
                documents=docs,
                limit=limit,
                offset=offset,
            )
        except Exception as e:
            logger.error(f"List documents failed: {e}", exc_info=True)
            raise APIException(
                error="list_error",
                message="Error listing documents",
                detail=_sanitize_error(e),
            ) from e

    @router.delete("/documents/{document_id}", response_model=DeleteResponse, tags=["Documents"])
    async def delete_document(
        document_id: str,
    ):
        """Elimina un documento del índice."""
        try:
            deleted = rag_service.delete_document(document_id)
            if not deleted:
                raise HTTPException(
                    status_code=404,
                    detail=f"Documento no encontrado: {document_id}",
                )
            return DeleteResponse(
                status="success",
                message="Documento eliminado correctamente",
                document_id=document_id,
            )
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Delete document failed: {e}", exc_info=True)
            raise APIException(
                error="delete_error",
                message="Error deleting document",
                detail=_sanitize_error(e),
            ) from e

    @router.get("/llm/providers", tags=["LLM"])
    async def get_llm_providers():
        """Lista providers de LLM disponibles."""
        providers = []
        for provider_id, config in PROVIDER_CONFIG.items():
            providers.append(
                {
                    "id": provider_id,
                    "models": config["models"],
                    "default_model": config["default_model"],
                    "supports_streaming": config["supports_streaming"],
                }
            )

        local_info = {"name": "llama.cpp"}
        try:
            chain_llm = getattr(rag_service.chain, "llm", None)
            if chain_llm and hasattr(chain_llm, "model_path"):
                local_info["model"] = os.path.basename(chain_llm.model_path)
        except (ValueError, TypeError, AttributeError):
            pass
        except Exception:
            pass

        return {"providers": providers, "local": local_info}

    @router.get("/llm/models/{provider}", tags=["LLM"])
    async def get_provider_models(provider: str):
        """Lista modelos disponibles para un provider cloud."""
        provider = provider.lower()
        if provider not in PROVIDER_CONFIG:
            raise HTTPException(
                status_code=404,
                detail=(
                    f"Provider '{provider}' no encontrado. "
                    f"Providers: {list(PROVIDER_CONFIG.keys())}"
                ),
            )

        config = PROVIDER_CONFIG[provider]
        return {
            "provider": provider,
            "models": config["models"],
            "default": config["default_model"],
        }

    return router


def create_app(rag_service: RAGService) -> "FastAPI":
    """
    Crea la aplicación FastAPI completa con middleware y routers.

    Args:
        rag_service: Instancia del servicio RAG

    Returns:
        Aplicación FastAPI configurada
    """
    from fastapi import FastAPI

    app_env = os.getenv("APP_ENV", "development").lower()
    is_production = app_env == "production"

    # Deshabilitar /docs y /redoc en producción (anti information disclosure)
    docs_url = None if is_production else "/docs"
    redoc_url = None if is_production else "/redoc"

    app = FastAPI(
        title="RAG API Local",
        description="API REST para sistema RAG local con llama.cpp",
        version="1.0.0",
        docs_url=docs_url,
        redoc_url=redoc_url,
    )

    # CORS restrictivo
    cors_origins_env = os.getenv("CORS_ALLOWED_ORIGINS", "").strip()
    if cors_origins_env == "*":
        cors_origins = ["*"]
        allow_credentials = False
        allow_methods = ["GET", "POST", "DELETE"]
        allow_headers = ["Authorization", "Content-Type"]
        if is_production:
            logger.warning("CORS=* en producción: solo sin credenciales; considera una lista explícita")
        else:
            logger.warning("CORS: allowing all origins (*) without credentials - development mode only")
    elif cors_origins_env:
        cors_origins = [o.strip() for o in cors_origins_env.split(",") if o.strip()]
        allow_credentials = True
        allow_methods = ["GET", "POST", "DELETE"]
        allow_headers = ["Authorization", "Content-Type"]
    else:
        cors_origins = []
        allow_credentials = False
        allow_methods = []
        allow_headers = []

    if cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cors_origins,
            allow_credentials=allow_credentials,
            allow_methods=allow_methods,
            allow_headers=allow_headers,
        )

    # Incluir router principal
    router = create_router(rag_service)
    app.include_router(router, prefix="/api/v1")

    # Root endpoint
    @app.get("/", tags=["Root"])
    async def root():
        """Redirecciona a la documentación de la API."""
        return {
            "message": "RAG API Local",
            "docs": "/docs",
            "health": "/api/v1/health",
        }

    return app
