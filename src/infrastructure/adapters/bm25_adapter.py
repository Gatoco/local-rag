"""
BM25Adapter - Implementación de búsqueda por keywords usando BM25.

BM25 (Best Matching 25) es el algoritmo estándar para búsqueda por keywords:
- Puntúa documentos según frecuencia de términos (TF) e inverso de frecuencia
  en corpus (IDF)
- Excelente para queries con términos técnicos, nombres propiosrios, o
  cuando se necesita matching exacto
- Complementario a búsqueda semántica (vectorial)

Usamos la librería `rank_bm25` que implementa Okapi BM25.

Flujo:
1. add_documents() → tokeniza y indexa
2. search(query) → tokeniza query, calcula BM25 scores, retorna top-k

Integración con búsqueda híbrida:
- BM25Adapter provee búsqueda por keywords
- ChromaDBAdapter provee búsqueda semántica
- ChromaDBAdapter.search_hybrid() combina ambos con RRF
"""

import logging
import re
from typing import Any



logger = logging.getLogger(__name__)


class BM25Adapter:
    """
    Adapter para búsqueda por keywords usando BM25 (Okapi).

    Attributes:
        _documents: Lista de documentos indexados
        _tokenized_corpus: Corpus tokenizado para BM25
        _bm25: Instancia del modelo BM25 (lazy loading)

    Example:
        adapter = BM25Adapter()
        adapter.add_documents(doc_list)
        results = adapter.search("Python programming", k=4)
        # results = [(doc1, 3.2), (doc2, 1.8), ...]
    """

    def __init__(self, language: str = "en"):
        """
        Inicializa el adapter BM25.

        Args:
            language: Idioma para tokenización ('en' o 'es'). Afecta stopwords.
        """
        self.language = language
        self._documents: list[Any] = []
        self._tokenized_corpus: list[list[str]] = []
        self._bm25: Any = None
        self._stopwords = self._load_stopwords(language)

        logger.debug(f"BM25Adapter inicializado (language={language})")

    def _load_stopwords(self, language: str) -> set[str]:
        """Carga stopwords según idioma. Usa lista mínima para no agregar dependencias."""
        if language == "es":
            return {
                "el", "la", "los", "las", "un", "una", "unos", "unas",
                "de", "del", "al", "a", "ante", "bajo", "con", "contra",
                "desde", "en", "entre", "hacia", "hasta", "para", "por",
                "sin", "sobre", "tras", "y", "o", "u", "ni", "que", "se",
                "es", "son", "ser", "estar", "como", "más", "menos",
                "su", "sus", "lo", "le", "les", "me", "te", "nos",
            }
        return {
            "the", "a", "an", "and", "or", "but", "in", "on", "at",
            "to", "for", "of", "with", "by", "from", "is", "are",
            "was", "were", "be", "been", "being", "have", "has", "had",
            "do", "does", "did", "will", "would", "could", "should",
            "this", "that", "these", "those", "it", "its",
        }

    def _tokenize(self, text: str) -> list[str]:
        """
        Tokeniza texto en palabras minúsculas, filtrando stopwords.

        Args:
            text: Texto a tokenizar

        Returns:
            Lista de tokens (palabras) minúsculas, sin stopwords ni puntuación
        """
        if not text:
            return []
        tokens = re.findall(r"\b\w+\b", text.lower())
        return [t for t in tokens if t not in self._stopwords and len(t) > 1]

    def _get_document_text(self, doc: Any) -> str:
        """Extrae texto de un documento, soportando formatos LangChain y dict."""
        if hasattr(doc, "page_content"):
            return str(doc.page_content)
        if isinstance(doc, dict):
            return str(doc.get("page_content", doc.get("content", "")))
        return str(doc)

    def add_documents(self, documents: list[Any]) -> None:
        """
        Indexa documentos para búsqueda BM25.

        Args:
            documents: Lista de documentos a indexar (LangChain Document o dict)
        """
        self._documents.extend(documents)
        for doc in documents:
            text = self._get_document_text(doc)
            self._tokenized_corpus.append(self._tokenize(text))

        # Re-crear el modelo BM25 con el corpus actualizado
        self._rebuild_index()
        logger.debug(f"BM25 indexado: {len(self._documents)} documentos totales")

    def _rebuild_index(self) -> None:
        """Reconstruye el modelo BM25 con el corpus actual."""
        if not self._tokenized_corpus:
            self._bm25 = None
            return
        try:
            from rank_bm25 import BM25Okapi
            self._bm25 = BM25Okapi(self._tokenized_corpus)
        except ImportError:
            logger.warning(
                "rank_bm25 no instalado. Instala con: pip install rank-bm25"
            )
            self._bm25 = None

    def search(self, query: str, k: int = 4) -> list[tuple[Any, float]]:
        """
        Busca documentos por keywords usando BM25.

        Args:
            query: La consulta del usuario
            k: Número máximo de documentos a retornar

        Returns:
            Lista de tuplas (documento, score) ordenadas por score descendente.
            Score mayor = más relevante. Si no hay documentos indexados o
            rank_bm25 no está disponible, retorna lista vacía.

        Raises:
            Exception: Si hay un error en la búsqueda
        """
        if not self._documents or self._bm25 is None:
            return []

        try:
            tokenized_query = self._tokenize(query)
            if not tokenized_query:
                return []

            scores = self._bm25.get_scores(tokenized_query)

            # Crear pares (índice, score) y ordenar por score descendente
            indexed_scores = list(enumerate(scores))
            indexed_scores.sort(key=lambda x: x[1], reverse=True)

            # Tomar top-k con score > 0
            results = []
            for idx, score in indexed_scores[:k]:
                if score > 0:
                    results.append((self._documents[idx], float(score)))

            logger.debug(
                f"BM25 search: query='{query[:50]}', {len(results)} resultados con score>0"
            )
            return results

        except Exception as e:
            logger.error(f"Error en BM25 search: {e}")
            raise

    def clear(self) -> None:
        """Limpia el índice BM25."""
        self._documents = []
        self._tokenized_corpus = []
        self._bm25 = None
        logger.debug("Índice BM25 limpiado")

    def get_stats(self) -> dict[str, Any]:
        """Retorna estadísticas del índice BM25."""
        return {
            "document_count": len(self._documents),
            "language": self.language,
            "available": self._bm25 is not None,
        }
