"""
Tests para CrossEncoderReranker - reranking con cross-encoder.
"""

from unittest.mock import Mock, patch

from src.infrastructure.adapters.cross_encoder_reranker import (
    DEFAULT_CROSS_ENCODER_MODEL,
    CrossEncoderReranker,
)


def make_doc(content: str, doc_id: str | None = None):
    """Crea un mock de documento LangChain."""
    doc = Mock()
    doc.page_content = content
    doc.id = doc_id
    return doc


class TestCrossEncoderInit:
    """Tests para inicialización."""

    def test_init_default_model(self):
        reranker = CrossEncoderReranker()
        assert reranker.model_name == DEFAULT_CROSS_ENCODER_MODEL
        assert reranker._model is None
        assert reranker.device == "cpu"

    def test_init_custom_model(self):
        reranker = CrossEncoderReranker(model_name="custom/model")
        assert reranker.model_name == "custom/model"

    def test_init_custom_device(self):
        reranker = CrossEncoderReranker(device="cuda")
        assert reranker.device == "cuda"

    def test_init_custom_max_length(self):
        reranker = CrossEncoderReranker(max_length=256)
        assert reranker.max_length == 256


class TestCrossEncoderIsAvailable:
    """Tests para is_available()."""

    def test_is_available_false_when_no_library(self):
        reranker = CrossEncoderReranker()
        with patch.dict("sys.modules", {"sentence_transformers": None}):
            # Simular que no se puede importar
            import builtins
            real_import = builtins.__import__

            def mock_import(name, *args, **kwargs):
                if name == "sentence_transformers":
                    raise ImportError("No module named 'sentence_transformers'")
                return real_import(name, *args, **kwargs)

            with patch.object(builtins, "__import__", side_effect=mock_import):
                assert reranker.is_available() is False

    def test_is_available_true_when_model_loaded(self):
        reranker = CrossEncoderReranker()
        reranker._model = Mock()  # Simular modelo cargado
        assert reranker.is_available() is True


class TestCrossEncoderRerank:
    """Tests para rerank()."""

    def test_rerank_empty_documents(self):
        reranker = CrossEncoderReranker()
        result = reranker.rerank("query", [], top_k=4)
        assert result == []

    def test_rerank_single_document_returns_unchanged(self):
        reranker = CrossEncoderReranker()
        doc = make_doc("Single document")
        result = reranker.rerank("query", [doc], top_k=4)
        assert result == [doc]

    def test_rerank_without_model_returns_first_k(self):
        """Si el modelo no carga, debe hacer graceful degradation."""
        reranker = CrossEncoderReranker()
        reranker._load_error = "simulated error"

        docs = [make_doc("doc1"), make_doc("doc2"), make_doc("doc3")]
        with patch.object(reranker, "_load_model"):
            reranker._model = None
            result = reranker.rerank("query", docs, top_k=2)
        # Debe retornar los primeros 2 sin re-ordenar
        assert len(result) == 2
        assert result[0] == docs[0]

    def test_rerank_reorders_by_score(self):
        """Test que el reranker re-ordena documentos por score del cross-encoder."""
        reranker = CrossEncoderReranker()

        docs = [
            make_doc("irrelevant content", "1"),
            make_doc("highly relevant answer", "2"),
            make_doc("somewhat relevant", "3"),
        ]

        # Mock del modelo cross-encoder
        mock_model = Mock()
        # Simular scores: doc 2 es el más relevante, luego doc 3, luego doc 1
        mock_model.predict.return_value = [0.1, 0.9, 0.5]
        reranker._model = mock_model

        result = reranker.rerank("relevant query", docs, top_k=3)

        # Debe estar re-ordenado: doc2 (0.9), doc3 (0.5), doc1 (0.1)
        assert result[0].id == "2"
        assert result[1].id == "3"
        assert result[2].id == "1"

    def test_rerank_limits_to_top_k(self):
        reranker = CrossEncoderReranker()

        docs = [make_doc(f"doc{i}", str(i)) for i in range(5)]
        mock_model = Mock()
        mock_model.predict.return_value = [0.5, 0.4, 0.3, 0.2, 0.1]
        reranker._model = mock_model

        result = reranker.rerank("query", docs, top_k=2)
        assert len(result) == 2

    def test_rerank_calls_predict_with_pairs(self):
        reranker = CrossEncoderReranker()

        docs = [make_doc("doc1 content"), make_doc("doc2 content")]
        mock_model = Mock()
        mock_model.predict.return_value = [0.3, 0.7]
        reranker._model = mock_model

        reranker.rerank("test query", docs, top_k=2)

        # Verificar que predict fue llamado con pares (query, doc_text)
        call_args = mock_model.predict.call_args
        pairs = call_args[0][0]
        assert len(pairs) == 2
        assert pairs[0] == ("test query", "doc1 content")
        assert pairs[1] == ("test query", "doc2 content")


class TestCrossEncoderGetDocumentText:
    """Tests para extracción de texto."""

    def test_get_text_from_langchain_doc(self):
        reranker = CrossEncoderReranker()
        doc = Mock()
        doc.page_content = "Hello"
        assert reranker._get_document_text(doc) == "Hello"

    def test_get_text_from_dict(self):
        reranker = CrossEncoderReranker()
        assert reranker._get_document_text({"page_content": "Hello"}) == "Hello"

    def test_get_text_from_string(self):
        reranker = CrossEncoderReranker()
        assert reranker._get_document_text("Hello") == "Hello"


class TestCrossEncoderStats:
    """Tests para get_stats()."""

    def test_stats_not_loaded(self):
        reranker = CrossEncoderReranker()
        stats = reranker.get_stats()
        assert stats["loaded"] is False
        assert stats["model_name"] == DEFAULT_CROSS_ENCODER_MODEL
        assert stats["device"] == "cpu"

    def test_stats_loaded(self):
        reranker = CrossEncoderReranker()
        reranker._model = Mock()
        stats = reranker.get_stats()
        assert stats["loaded"] is True
