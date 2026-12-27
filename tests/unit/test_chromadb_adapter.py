import pytest
from unittest.mock import Mock, MagicMock, patch


class TestChromaDBAdapterInit:
    def test_init_with_valid_params(self):
        from src.infrastructure.adapters.chromadb_adapter import ChromaDBAdapter

        mock_embedding_port = Mock()
        mock_embedding_port.get_embeddings_model.return_value = Mock()

        with patch("chromadb.PersistentClient"):
            adapter = ChromaDBAdapter(
                embedding_port=mock_embedding_port,
                persist_directory="./test_chroma",
                collection_name="test_collection",
            )

        assert adapter.persist_directory == "./test_chroma"
        assert adapter.collection_name == "test_collection"

    def test_init_stores_embedding_model(self):
        from src.infrastructure.adapters.chromadb_adapter import ChromaDBAdapter

        mock_embedding_port = Mock()
        mock_model = Mock()
        mock_embedding_port.get_embeddings_model.return_value = mock_model

        with patch("chromadb.PersistentClient"):
            adapter = ChromaDBAdapter(embedding_port=mock_embedding_port)

        assert adapter.embedding_model == mock_model


class TestChromaDBAdapterCount:
    def test_count_returns_int(self):
        from src.infrastructure.adapters.chromadb_adapter import ChromaDBAdapter

        mock_embedding_port = Mock()
        mock_embedding_port.get_embeddings_model.return_value = Mock()

        with patch("chromadb.PersistentClient"):
            adapter = ChromaDBAdapter(embedding_port=mock_embedding_port)
            adapter._collection.count.return_value = 42

            result = adapter.count()

            assert result == 42
            assert isinstance(result, int)

    def test_count_calls_collection_count(self):
        from src.infrastructure.adapters.chromadb_adapter import ChromaDBAdapter

        mock_embedding_port = Mock()
        mock_embedding_port.get_embeddings_model.return_value = Mock()

        with patch("chromadb.PersistentClient"):
            adapter = ChromaDBAdapter(embedding_port=mock_embedding_port)
            adapter._collection.count.return_value = 10

            adapter.count()

            adapter._collection.count.assert_called_once()

    def test_count_exception_raises_chromadb_error(self):
        from src.infrastructure.adapters.chromadb_adapter import ChromaDBAdapter, ChromaDBError

        mock_embedding_port = Mock()
        mock_embedding_port.get_embeddings_model.return_value = Mock()

        with patch("chromadb.PersistentClient"):
            adapter = ChromaDBAdapter(embedding_port=mock_embedding_port)
            adapter._collection.count.side_effect = Exception("DB error")

            with pytest.raises(ChromaDBError):
                adapter.count()


class TestChromaDBAdapterAddDocuments:
    def test_add_documents_single_batch(self):
        from src.infrastructure.adapters.chromadb_adapter import ChromaDBAdapter

        mock_embedding_port = Mock()
        mock_embedding_port.get_embeddings_model.return_value = Mock()

        with patch("chromadb.PersistentClient"):
            adapter = ChromaDBAdapter(embedding_port=mock_embedding_port)

            doc1 = Mock()
            doc1.page_content = "text1"
            doc1.metadata = {"source": "a"}
            doc2 = Mock()
            doc2.page_content = "text2"
            doc2.metadata = {"source": "b"}
            docs = [doc1, doc2]
            adapter.add_documents(docs)

            adapter._collection.add.assert_called_once()

    def test_add_documents_multiple_batches(self):
        from src.infrastructure.adapters.chromadb_adapter import ChromaDBAdapter

        mock_embedding_port = Mock()
        mock_embedding_port.get_embeddings_model.return_value = Mock()

        with patch("chromadb.PersistentClient"):
            adapter = ChromaDBAdapter(embedding_port=mock_embedding_port)
            adapter._collection.add = Mock()

            docs = []
            for i in range(15):
                d = Mock()
                d.page_content = f"text{i}"
                d.metadata = {}
                docs.append(d)
            adapter.add_documents(docs, batch_size=5)

            assert adapter._collection.add.call_count == 3

    def test_add_documents_with_ids(self):
        from src.infrastructure.adapters.chromadb_adapter import ChromaDBAdapter

        mock_embedding_port = Mock()
        mock_embedding_port.get_embeddings_model.return_value = Mock()

        with patch("chromadb.PersistentClient"):
            adapter = ChromaDBAdapter(embedding_port=mock_embedding_port)
            adapter._collection.add = Mock()

            doc1 = Mock()
            doc1.page_content = "text1"
            doc1.metadata = {}
            doc2 = Mock()
            doc2.page_content = "text2"
            doc2.metadata = {}
            docs = [doc1, doc2]
            ids = ["id1", "id2"]
            adapter.add_documents(docs, ids=ids)

            call_args = adapter._collection.add.call_args
            assert call_args.kwargs.get("ids") == ids


class TestChromaDBAdapterSearchSimilar:
    def test_search_similar_returns_list(self):
        from src.infrastructure.adapters.chromadb_adapter import ChromaDBAdapter

        mock_embedding_port = Mock()
        mock_embedding_port.get_embeddings_model.return_value = Mock()

        with patch("chromadb.PersistentClient"):
            adapter = ChromaDBAdapter(embedding_port=mock_embedding_port)
            adapter._collection.query.return_value = {
                "ids": [["id1", "id2"]],
                "documents": [["text1", "text2"]],
                "metadatas": [[{}, {}]],
                "distances": [[0.1, 0.2]],
            }

            result = adapter.search_similar("test query", k=5)

            assert isinstance(result, list)
            assert len(result) == 2

    def test_search_similar_calls_collection_query(self):
        from src.infrastructure.adapters.chromadb_adapter import ChromaDBAdapter

        mock_embedding_port = Mock()
        mock_embedding_port.get_embeddings_model.return_value = Mock()

        with patch("chromadb.PersistentClient"):
            adapter = ChromaDBAdapter(embedding_port=mock_embedding_port)
            adapter._collection.query.return_value = {
                "ids": [[]],
                "documents": [[]],
                "metadatas": [[]],
                "distances": [[]],
            }

            adapter.search_similar("query", k=7)

            adapter._collection.query.assert_called_once_with(
                query_texts=["query"],
                n_results=7,
                include=["documents", "metadatas", "distances"],
            )

    def test_search_similar_default_k(self):
        from src.infrastructure.adapters.chromadb_adapter import ChromaDBAdapter

        mock_embedding_port = Mock()
        mock_embedding_port.get_embeddings_model.return_value = Mock()

        with patch("chromadb.PersistentClient"):
            adapter = ChromaDBAdapter(embedding_port=mock_embedding_port)
            adapter._collection.query.return_value = {
                "ids": [[]],
                "documents": [[]],
                "metadatas": [[]],
                "distances": [[]],
            }

            adapter.search_similar("query")

            adapter._collection.query.assert_called_once_with(
                query_texts=["query"],
                n_results=4,
                include=["documents", "metadatas", "distances"],
            )


class TestChromaDBAdapterListDocuments:
    def test_list_documents_returns_tuple(self):
        from src.infrastructure.adapters.chromadb_adapter import ChromaDBAdapter

        mock_embedding_port = Mock()
        mock_embedding_port.get_embeddings_model.return_value = Mock()

        with patch("chromadb.PersistentClient"):
            adapter = ChromaDBAdapter(embedding_port=mock_embedding_port)
            adapter._collection.count.return_value = 100
            adapter._collection.get.return_value = {
                "ids": ["id1", "id2"],
                "metadatas": [{"source": "a"}, {"source": "b"}],
            }

            docs, total = adapter.list_documents(limit=10, offset=0)

            assert isinstance(docs, list)
            assert total == 100

    def test_list_documents_empty_when_offset_exceeds_total(self):
        from src.infrastructure.adapters.chromadb_adapter import ChromaDBAdapter

        mock_embedding_port = Mock()
        mock_embedding_port.get_embeddings_model.return_value = Mock()

        with patch("chromadb.PersistentClient"):
            adapter = ChromaDBAdapter(embedding_port=mock_embedding_port)
            adapter._collection.count.return_value = 10

            docs, total = adapter.list_documents(limit=10, offset=15)

            assert docs == []
            assert total == 10


class TestChromaDBAdapterDeleteDocument:
    def test_delete_document_returns_true(self):
        from src.infrastructure.adapters.chromadb_adapter import ChromaDBAdapter

        mock_embedding_port = Mock()
        mock_embedding_port.get_embeddings_model.return_value = Mock()

        with patch("chromadb.PersistentClient"):
            adapter = ChromaDBAdapter(embedding_port=mock_embedding_port)
            adapter._collection.get.return_value = {"ids": ["doc_id"]}

            result = adapter.delete_document("doc_id")

            assert result is True
            adapter._collection.delete.assert_called_once_with(ids=["doc_id"])

    def test_delete_document_exception_raises_chromadb_error(self):
        from src.infrastructure.adapters.chromadb_adapter import ChromaDBAdapter, ChromaDBError

        mock_embedding_port = Mock()
        mock_embedding_port.get_embeddings_model.return_value = Mock()

        with patch("chromadb.PersistentClient"):
            adapter = ChromaDBAdapter(embedding_port=mock_embedding_port)
            adapter._collection.delete.side_effect = Exception("Not found")

            with pytest.raises(ChromaDBError):
                adapter.delete_document("nonexistent")
