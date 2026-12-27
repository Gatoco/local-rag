from unittest.mock import Mock, patch

import pytest

from src.infrastructure.adapters.chromadb_adapter import ChromaDBAdapter


def make_doc(content: str):
    doc = Mock(spec=[])
    doc.page_content = content
    doc.metadata = {}
    return doc


def get_mock_adapter():
    with patch("chromadb.PersistentClient") as mock_client:
        mock_collection = Mock()
        mock_client.return_value.get_or_create_collection.return_value = mock_collection
        mock_embedding = Mock()
        mock_embedding.get_embeddings_model.return_value = Mock()
        adapter = ChromaDBAdapter(embedding_port=mock_embedding)
        return adapter


class TestChromaDBSearchHybrid:
    def test_hybrid_fallback_to_semantic_when_no_keyword_search(self):
        adapter = get_mock_adapter()
        adapter._collection.query.return_value = {
            "ids": [["id1"]],
            "documents": [["result"]],
            "metadatas": [[{}]],
            "distances": [[0.1]],
        }

        result = adapter.search_hybrid("query", k=4, keyword_search=None)

        assert len(result) == 1
        adapter._collection.query.assert_called_once_with(
            query_texts=["query"],
            n_results=4,
            include=["documents", "metadatas", "distances"],
        )

    def test_hybrid_uses_semantic_only_when_keyword_returns_empty(self):
        adapter = get_mock_adapter()
        adapter._collection.query.return_value = {
            "ids": [["id1", "id2"]],
            "documents": [["result 1", "result 2"]],
            "metadatas": [[{}, {}]],
            "distances": [[0.1, 0.2]],
        }

        mock_keyword = Mock()
        mock_keyword.search.return_value = []

        result = adapter.search_hybrid("query", k=2, keyword_search=mock_keyword)

        assert len(result) == 2

    def test_hybrid_combines_semantic_and_keyword_with_rrf(self):
        adapter = get_mock_adapter()

        semantic_docs = [
            make_doc("alpha content"),
            make_doc("beta content"),
            make_doc("gamma content"),
        ]
        keyword_doc_d = make_doc("delta content")
        keyword_results = [
            (semantic_docs[1], 2.5),
            (semantic_docs[2], 1.8),
            (keyword_doc_d, 1.2),
        ]

        adapter._collection.query.return_value = {
            "ids": [["a", "b", "c"]],
            "documents": [["alpha content", "beta content", "gamma content"]],
            "metadatas": [[{}, {}, {}]],
            "distances": [[0.1, 0.2, 0.3]],
        }
        mock_keyword = Mock()
        mock_keyword.search.return_value = keyword_results

        result = adapter.search_hybrid("query", k=4, keyword_search=mock_keyword)

        assert len(result) == 4
        result_contents = [doc.page_content for doc in result]
        assert len(result) == 4
        assert "alpha content" in result_contents
        assert "beta content" in result_contents
        assert "gamma content" in result_contents
        assert "delta content" in result_contents

    def test_hybrid_limits_to_k(self):
        adapter = get_mock_adapter()

        semantic_docs = [make_doc(f"doc{i}") for i in range(5)]
        keyword_results = [(doc, float(i)) for i, doc in enumerate(semantic_docs)]

        adapter._collection.query.return_value = {
            "ids": [[str(i) for i in range(5)]],
            "documents": [[f"doc{i}" for i in range(5)]],
            "metadatas": [[{} for _ in range(5)]],
            "distances": [[float(i) for i in range(5)]],
        }
        mock_keyword = Mock()
        mock_keyword.search.return_value = keyword_results

        result = adapter.search_hybrid("query", k=2, keyword_search=mock_keyword)

        assert len(result) == 2

    def test_hybrid_handles_keyword_search_exception(self):
        adapter = get_mock_adapter()
        adapter._collection.query.return_value = {
            "ids": [["id1"]],
            "documents": [["result"]],
            "metadatas": [[{}]],
            "distances": [[0.1]],
        }

        mock_keyword = Mock()
        mock_keyword.search.side_effect = Exception("BM25 error")

        result = adapter.search_hybrid("query", k=1, keyword_search=mock_keyword)

        assert len(result) == 1

    def test_hybrid_propagates_semantic_search_error(self):
        from src.infrastructure.adapters.chromadb_adapter import ChromaDBError

        adapter = get_mock_adapter()
        adapter._collection.query.side_effect = Exception("DB error")

        mock_keyword = Mock()
        mock_keyword.search.return_value = []

        with pytest.raises(ChromaDBError):
            adapter.search_hybrid("query", k=4, keyword_search=mock_keyword)

    def test_hybrid_retrieves_more_for_fusion(self):
        adapter = get_mock_adapter()
        adapter._collection.query.return_value = {
            "ids": [[]],
            "documents": [[]],
            "metadatas": [[]],
            "distances": [[]],
        }

        mock_keyword = Mock()
        mock_keyword.search.return_value = []

        adapter.search_hybrid("query", k=4, keyword_search=mock_keyword)

        call_args = adapter._collection.query.call_args
        assert call_args[1]["n_results"] == 12

    def test_hybrid_uses_content_as_key_when_no_id(self):
        adapter = get_mock_adapter()

        doc1 = make_doc("same content")
        doc2 = make_doc("same content")
        doc3 = make_doc("different content")

        adapter._collection.query.return_value = {
            "ids": [["id1", "id3"]],
            "documents": [["same content", "different content"]],
            "metadatas": [[{}, {}]],
            "distances": [[0.1, 0.2]],
        }

        mock_keyword = Mock()
        mock_keyword.search.return_value = [(doc2, 1.5), (doc3, 0.8)]

        result = adapter.search_hybrid("query", k=3, keyword_search=mock_keyword)

        assert len(result) == 2


class TestChromaDBKeywordSearchIntegration:
    def test_init_with_keyword_search(self):
        with patch("chromadb.PersistentClient") as mock_client:
            mock_collection = Mock()
            mock_client.return_value.get_or_create_collection.return_value = mock_collection
            mock_embedding = Mock()
            mock_embedding.get_embeddings_model.return_value = Mock()
            mock_keyword = Mock()

            adapter = ChromaDBAdapter(
                embedding_port=mock_embedding,
                keyword_search=mock_keyword,
            )

            assert adapter.keyword_search == mock_keyword

    def test_add_documents_syncs_keyword_index(self):
        with patch("chromadb.PersistentClient") as mock_client:
            mock_collection = Mock()
            mock_client.return_value.get_or_create_collection.return_value = mock_collection
            mock_embedding = Mock()
            mock_embedding.get_embeddings_model.return_value = Mock()
            mock_keyword = Mock()

            adapter = ChromaDBAdapter(
                embedding_port=mock_embedding,
                keyword_search=mock_keyword,
            )
            adapter._collection.add = Mock()

            doc = make_doc("test")
            adapter.add_documents([doc])

            mock_keyword.add_documents.assert_called_once_with([doc])

    def test_add_documents_without_keyword_search(self):
        with patch("chromadb.PersistentClient") as mock_client:
            mock_collection = Mock()
            mock_client.return_value.get_or_create_collection.return_value = mock_collection
            mock_embedding = Mock()
            mock_embedding.get_embeddings_model.return_value = Mock()

            adapter = ChromaDBAdapter(embedding_port=mock_embedding)
            adapter._collection.add = Mock()

            doc = make_doc("test")
            adapter.add_documents([doc])

            adapter._collection.add.assert_called_once()
