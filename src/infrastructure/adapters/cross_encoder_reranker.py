"""
CrossEncoderReranker - Reranking usando cross-encoders de sentence-transformers.

Un cross-encoder evalúa la relevancia de un documento respecto a una query
procesando ambos juntos en un solo modelo transformer. Esto captura interacciones
query-document que los bi-encoders (embeddings) no pueden ver, resultando en
mejor ordenamiento.

Ventajas:
- Mejor precisión que bi-encoders para ranking
- Captura matices semánticos query-document
- Modelos pequeños y rápidos (MiniLM ~80MB)

Desventajas:
- Más lento que bi-encoders (procesa cada par query-doc individualmente)
- Requiere descargar modelo (lazy loading)

Modelo por defecto: cross-encoder/ms-marco-MiniLM-L-12-v2
- Optimizado para passage ranking (MS MARCO dataset)
- 33M parámetros, rápido en CPU
- Buen balance precisión/velocidad

Flujo:
1. Recibe query + lista de documentos recuperados (de cualquier retriever)
2. Para cada documento, calcula score de relevancia con cross-encoder
3. Re-ordena documentos por score descendente
4. Retorna top-k documentos re-ordenados
"""

import logging
from typing import Any



logger = logging.getLogger(__name__)

DEFAULT_CROSS_ENCODER_MODEL = "cross-encoder/ms-marco-MiniLM-L-12-v2"


class CrossEncoderReranker:
    """
    Reranker basado en cross-encoder de sentence-transformers.

    Usa lazy loading: el modelo solo se carga la primera vez que se usa.
    Esto evita descargar modelos si no se usa reranking.

    Attributes:
        model_name: Nombre del modelo de HuggingFace
        _model: Instancia del CrossEncoder (lazy loaded)
        max_length: Longitud máxima de tokens por par query-doc

    Example:
        reranker = CrossEncoderReranker()
        if reranker.is_available():
            reranked = reranker.rerank("What is RAG?", docs, top_k=4)
    """

    def __init__(
        self,
        model_name: str = DEFAULT_CROSS_ENCODER_MODEL,
        max_length: int = 512,
        device: str = "cpu",
    ):
        """
        Inicializa el reranker (sin cargar el modelo aún).

        Args:
            model_name: Modelo de HuggingFace para cross-encoder
            max_length: Longitud máxima de tokens por par query-doc
            device: Dispositivo de inferencia ('cpu' o 'cuda')
        """
        self.model_name = model_name
        self.max_length = max_length
        self.device = device
        self._model: Any = None
        self._load_error: str | None = None

        logger.debug(
            f"CrossEncoderReranker configurado: model={model_name}, device={device}"
        )

    def _load_model(self) -> None:
        """Carga el modelo cross-encoder (lazy loading)."""
        if self._model is not None:
            return

        try:
            from sentence_transformers import CrossEncoder

            self._model = CrossEncoder(
                self.model_name,
                max_length=self.max_length,
                device=self.device,
            )
            logger.info(f"Cross-encoder cargado: {self.model_name}")
        except ImportError:
            self._load_error = (
                "sentence-transformers no instalado. "
                "Instala con: pip install sentence-transformers"
            )
            logger.warning(self._load_error)
        except Exception as e:
            self._load_error = f"Error cargando cross-encoder {self.model_name}: {e}"
            logger.error(self._load_error)

    def _get_document_text(self, doc: Any) -> str:
        """Extrae texto de un documento, soportando formatos LangChain y dict."""
        if hasattr(doc, "page_content"):
            return str(doc.page_content)
        if isinstance(doc, dict):
            return str(doc.get("page_content", doc.get("content", "")))
        return str(doc)

    def rerank(
        self,
        query: str,
        documents: list[Any],
        top_k: int = 4,
    ) -> list[Any]:
        """
        Re-ordena documentos según relevancia usando cross-encoder.

        Args:
            query: La pregunta/consulta del usuario
            documents: Lista de documentos recuperados (de cualquier retriever)
            top_k: Número de documentos a retornar

        Returns:
            Lista de documentos re-ordenados (más relevantes primero),
            limitada a top_k. Si el modelo no está disponible, retorna
            los documentos originales sin re-ordenar (graceful degradation).

        Raises:
            Exception: Si hay un error en el reranking
        """
        if not documents:
            return []

        if len(documents) <= top_k and len(documents) == 1:
            return documents

        self._load_model()

        if self._model is None:
            logger.warning(
                f"Cross-encoder no disponible, retornando {min(top_k, len(documents))} "
                f"documentos sin re-ordenar: {self._load_error}"
            )
            return documents[:top_k]

        try:
            # Crear pares (query, document_text) para el cross-encoder
            pairs = [(query, self._get_document_text(doc)) for doc in documents]

            # Calcular scores de relevancia
            scores = self._model.predict(pairs)

            # Re-ordenar documentos por score descendente
            doc_score_pairs = list(zip(documents, scores, strict=True))
            doc_score_pairs.sort(key=lambda x: x[1], reverse=True)

            reranked = [doc for doc, _ in doc_score_pairs[:top_k]]

            logger.info(
                f"Reranking completado: {len(documents)} → {len(reranked)} documentos "
                f"(model={self.model_name})"
            )

            return reranked

        except Exception as e:
            logger.error(f"Error en reranking: {e}")
            raise

    def is_available(self) -> bool:
        """
        Verifica si el cross-encoder está disponible.

        Returns:
            True si el modelo está cargado o puede cargarse, False si
            sentence-transformers no está instalado.
        """
        if self._model is not None:
            return True

        try:
            import sentence_transformers  # noqa: F401
            return True
        except ImportError:
            return False

    def get_stats(self) -> dict[str, Any]:
        """Retorna estadísticas del reranker."""
        return {
            "model_name": self.model_name,
            "loaded": self._model is not None,
            "available": self.is_available(),
            "device": self.device,
            "max_length": self.max_length,
        }
