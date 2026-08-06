import logging
import uuid
from typing import Any, cast

import chromadb
from chromadb import EmbeddingFunction

from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever



logger = logging.getLogger(__name__)


class ChromaDBError(Exception):
    pass


class ChromaDBConnectionError(ChromaDBError):
    pass


class _ChromaDBRetriever(BaseRetriever):
    """Retriever sobre ChromaDB compatible con langchain-core (Runnable)."""

    k: int = 4
    collection: Any = None

    def _get_relevant_documents(self, query: str) -> list[Document]:
        results = self.collection.query(
            query_texts=[query],
            n_results=self.k,
            include=["documents", "metadatas", "distances"],
        )
        docs = []
        for i in range(len(results["ids"][0])):
            docs.append(Document(
                page_content=results["documents"][0][i],
                metadata=results["metadatas"][0][i] if results["metadatas"] else {},
            ))
        return docs


class _EmbeddingWrapper(EmbeddingFunction):
    def __init__(self, model):
        self._model = model

    def __call__(self, input: list[str]) -> list[list[float]]:
        return self._model.embed_documents(input)

    @staticmethod
    def name() -> str:
        return "custom_embedding_wrapper"

    def get_config(self) -> dict[str, Any]:
        return {}


class ChromaDBAdapter:
    def __init__(
        self,
        embedding_port,
        persist_directory: str = "./chroma_db",
        collection_name: str = "local_rag_docs",
        keyword_search: Any = None,
    ):
        self.embedding_model = embedding_port.get_embeddings_model()
        self.persist_directory = persist_directory
        self.collection_name = collection_name
        self.keyword_search = keyword_search

        self._client = chromadb.PersistentClient(path=self.persist_directory)
        self._collection = self._client.get_or_create_collection(
            name=self.collection_name,
            embedding_function=_EmbeddingWrapper(self.embedding_model),
        )

    @property
    def vector_store(self):
        return self

    def add_documents(
        self, documents: list[Any], ids: list[str] | None = None, batch_size: int = 500
    ):
        try:
            for i in range(0, len(documents), batch_size):
                batch_docs = documents[i : i + batch_size]
                batch_ids = ids[i : i + batch_size] if ids else [
                    f"doc-{uuid.uuid4()}" for _ in batch_docs
                ]
                texts = [doc.page_content for doc in batch_docs]
                metadatas = [doc.metadata for doc in batch_docs]
                self._collection.add(
                    documents=texts,
                    metadatas=metadatas,
                    ids=batch_ids,
                )

            if self.keyword_search is not None:
                self.keyword_search.add_documents(documents)
                logger.debug(f"Keyword index sincronizado: {len(documents)} documentos")
        except Exception as e:
            raise ChromaDBError(f"Error adding documents to ChromaDB: {e}") from e

    def search_similar(self, query: str, k: int = 4) -> list[Any]:
        try:
            results = self._collection.query(
                query_texts=[query],
                n_results=k,
                include=["documents", "metadatas", "distances"],
            )
            docs = []
            for i in range(len(results["ids"][0])):
                docs.append(Document(
                    page_content=results["documents"][0][i],
                    metadata=results["metadatas"][0][i] if results["metadatas"] else {},
                ))
            return cast(list[Any], docs)
        except Exception as e:
            raise ChromaDBError(f"Error searching in ChromaDB: {e}") from e

    def search_hybrid(
        self,
        query: str,
        k: int = 4,
        keyword_search: Any = None,
        rrf_k: int = 60,
    ) -> list[Any]:
        ks = keyword_search if keyword_search is not None else self.keyword_search

        if ks is None:
            return self.search_similar(query, k=k)

        semantic_k = max(k * 3, 10)
        try:
            semantic_results = self._collection.query(
                query_texts=[query],
                n_results=semantic_k,
                include=["documents", "metadatas", "distances"],
            )
            semantic_docs = []
            for i in range(len(semantic_results["ids"][0])):
                semantic_docs.append(Document(
                    page_content=semantic_results["documents"][0][i],
                    metadata=semantic_results["metadatas"][0][i] if semantic_results["metadatas"] else {},
                ))
        except Exception as e:
            raise ChromaDBError(f"Error in hybrid semantic search: {e}") from e

        try:
            keyword_results = ks.search(query, k=semantic_k)
        except Exception as e:
            logger.warning(f"Keyword search failed, using semantic only: {e}")
            return cast(list[Any], semantic_docs[:k])

        if not keyword_results:
            logger.debug("No keyword results, using semantic only")
            return cast(list[Any], semantic_docs[:k])

        def doc_key(doc: Any) -> str:
            if hasattr(doc, "id") and doc.id:
                return str(doc.id)
            if hasattr(doc, "page_content"):
                return str(doc.page_content)[:200]
            return str(doc)[:200]

        semantic_ranks = {doc_key(doc): i + 1 for i, doc in enumerate(semantic_docs)}
        keyword_ranks = {
            doc_key(doc): i + 1
            for i, (doc, _score) in enumerate(keyword_results)
        }

        all_doc_keys = set(semantic_ranks.keys()) | set(keyword_ranks.keys())

        doc_map: dict[str, Any] = {}
        for doc in semantic_docs:
            key = doc_key(doc)
            if key not in doc_map:
                doc_map[key] = doc
        for doc, _score in keyword_results:
            key = doc_key(doc)
            if key not in doc_map:
                doc_map[key] = doc

        rrf_scores: dict[str, float] = {}
        for key in all_doc_keys:
            score = 0.0
            if key in semantic_ranks:
                score += 1.0 / (rrf_k + semantic_ranks[key])
            if key in keyword_ranks:
                score += 1.0 / (rrf_k + keyword_ranks[key])
            rrf_scores[key] = score

        sorted_keys = sorted(rrf_scores.keys(), key=lambda x: rrf_scores[x], reverse=True)
        result = [doc_map[key] for key in sorted_keys[:k]]

        logger.info(
            f"Hybrid search: {len(semantic_docs)} semantic + "
            f"{len(keyword_results)} keyword → {len(result)} fused (RRF k={rrf_k})"
        )

        return cast(list[Any], result)

    def get_retriever(self, search_kwargs: dict[str, Any] | None = None) -> Any:
        if search_kwargs is None:
            search_kwargs = {"k": 4}
        return _ChromaDBRetriever(collection=self._collection, k=search_kwargs.get("k", 4))

    def count(self) -> int:
        try:
            return cast(int, self._collection.count())
        except Exception as e:
            raise ChromaDBError(f"Error counting documents: {e}") from e

    def list_documents(self, limit: int = 20, offset: int = 0) -> tuple[list[dict[str, Any]], int]:
        try:
            total = self.count()
            if offset >= total:
                return [], total

            results = self._collection.get(
                offset=offset,
                limit=limit,
                include=["metadatas"],
            )

            documents = []
            for doc_id, metadata in zip(results.get("ids", []), results.get("metadatas", []), strict=True):
                documents.append({
                    "id": doc_id,
                    "metadata": metadata or {},
                })

            return documents, total
        except Exception as e:
            raise ChromaDBError(f"Error listing documents: {e}") from e

    def delete_document(self, document_id: str) -> bool:
        try:
            existing = self._collection.get(ids=[document_id], limit=1)
            if not existing or not existing.get("ids"):
                return False
            self._collection.delete(ids=[document_id])
            return True
        except Exception as e:
            raise ChromaDBError(f"Error deleting document: {e}") from e

    def query_with_embeddings(
        self,
        query_embeddings: list[float],
        k: int = 4,
        include_documents: bool = True,
        include_metadatas: bool = True,
    ) -> dict[str, Any]:
        try:
            include = []
            if include_documents:
                include.append("documents")
            if include_metadatas:
                include.append("metadatas")

            results = self._collection.query(
                query_embeddings=[query_embeddings],
                n_results=k,
                include=include if include else ["documents"],
            )

            return cast(dict[str, Any], results)
        except Exception as e:
            raise ChromaDBError(f"Error querying with embeddings: {e}") from e

    def close(self) -> None:
        pass
