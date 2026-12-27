"""
Tests para BM25Adapter - búsqueda por keywords.
"""

from unittest.mock import Mock, patch

from src.infrastructure.adapters.bm25_adapter import BM25Adapter


def make_doc(content: str, doc_id: str | None = None):
    """Crea un mock de documento LangChain."""
    doc = Mock()
    doc.page_content = content
    doc.id = doc_id
    return doc


class TestBM25AdapterInit:
    """Tests para inicialización."""

    def test_init_default_language(self):
        adapter = BM25Adapter()
        assert adapter.language == "en"
        assert adapter._documents == []
        assert adapter._bm25 is None

    def test_init_spanish(self):
        adapter = BM25Adapter(language="es")
        assert adapter.language == "es"
        assert "el" in adapter._stopwords

    def test_init_english_stopwords(self):
        adapter = BM25Adapter(language="en")
        assert "the" in adapter._stopwords


class TestBM25Tokenization:
    """Tests para tokenización."""

    def test_tokenize_basic(self):
        adapter = BM25Adapter()
        tokens = adapter._tokenize("Hello world Python")
        assert "hello" in tokens
        assert "world" in tokens
        assert "python" in tokens

    def test_tokenize_filters_stopwords(self):
        adapter = BM25Adapter(language="en")
        tokens = adapter._tokenize("the quick brown fox")
        assert "the" not in tokens
        assert "quick" in tokens
        assert "fox" in tokens

    def test_tokenize_filters_short_words(self):
        adapter = BM25Adapter()
        tokens = adapter._tokenize("a an is x y")
        # Solo palabras de longitud > 1
        assert len(tokens) == 0

    def test_tokenize_lowercase(self):
        adapter = BM25Adapter()
        tokens = adapter._tokenize("PYTHON Programming")
        assert "python" in tokens
        assert "programming" in tokens

    def test_tokenize_empty_string(self):
        adapter = BM25Adapter()
        assert adapter._tokenize("") == []
        assert adapter._tokenize(None) == []

    def test_tokenize_punctuation(self):
        adapter = BM25Adapter()
        tokens = adapter._tokenize("hello, world! python.")
        assert "hello" in tokens
        assert "world" in tokens
        assert "python" in tokens


class TestBM25AddDocuments:
    """Tests para add_documents."""

    def test_add_documents_stores_them(self):
        adapter = BM25Adapter()
        docs = [make_doc("Python is great"), make_doc("Java is also good")]
        adapter.add_documents(docs)
        assert len(adapter._documents) == 2

    def test_add_documents_tokenizes_corpus(self):
        adapter = BM25Adapter()
        docs = [make_doc("Python programming language")]
        adapter.add_documents(docs)
        assert len(adapter._tokenized_corpus) == 1
        assert "python" in adapter._tokenized_corpus[0]

    def test_add_documents_rebuilds_index(self):
        adapter = BM25Adapter()
        with patch("src.infrastructure.adapters.bm25_adapter.BM25Adapter._rebuild_index") as mock_rebuild:
            docs = [make_doc("test document")]
            adapter.add_documents(docs)
            mock_rebuild.assert_called_once()

    def test_add_multiple_batches(self):
        adapter = BM25Adapter()
        docs1 = [make_doc("first batch")]
        docs2 = [make_doc("second batch")]
        adapter.add_documents(docs1)
        adapter.add_documents(docs2)
        assert len(adapter._documents) == 2


class TestBM25Search:
    """Tests para search()."""

    def test_search_empty_index_returns_empty(self):
        adapter = BM25Adapter()
        result = adapter.search("query", k=4)
        assert result == []

    def test_search_returns_tuples(self):
        adapter = BM25Adapter()
        # BM25 requiere múltiples documentos para que IDF funcione
        docs = [
            make_doc("Python programming language tutorial"),
            make_doc("Java programming language guide"),
            make_doc("Python is great for data science"),
        ]
        adapter.add_documents(docs)
        result = adapter.search("Python", k=4)
        assert isinstance(result, list)
        assert len(result) >= 1
        assert isinstance(result[0], tuple)
        assert result[0][0] == docs[0] or result[0][0] == docs[2]  # docs con "Python"
        assert isinstance(result[0][1], float)

    def test_search_filters_zero_scores(self):
        adapter = BM25Adapter()
        docs = [make_doc("Python programming")]
        adapter.add_documents(docs)
        # Query que no coincide
        result = adapter.search("javascript", k=4)
        assert result == []

    def test_search_empty_query_returns_empty(self):
        adapter = BM25Adapter()
        docs = [make_doc("Python programming")]
        adapter.add_documents(docs)
        result = adapter.search("", k=4)
        assert result == []

    def test_search_limits_to_k(self):
        adapter = BM25Adapter()
        docs = [
            make_doc("Python programming tutorial", "1"),
            make_doc("Python advanced guide", "2"),
            make_doc("Python for beginners", "3"),
            make_doc("Python best practices", "4"),
            make_doc("Python tips and tricks", "5"),
        ]
        adapter.add_documents(docs)
        result = adapter.search("Python", k=2)
        assert len(result) <= 2

    def test_search_ranks_by_relevance(self):
        adapter = BM25Adapter()
        docs = [
            make_doc("Python is a programming language", "1"),
            make_doc("The weather is nice today", "2"),
            make_doc("Python Python Python everywhere", "3"),
        ]
        adapter.add_documents(docs)
        result = adapter.search("Python", k=3)
        # El doc 3 tiene "Python" 3 veces, debería tener mayor score
        assert result[0][0].id == "3"

    def test_search_with_stopwords_only_returns_empty(self):
        adapter = BM25Adapter(language="en")
        docs = [make_doc("Python programming")]
        adapter.add_documents(docs)
        # Query con solo stopwords
        result = adapter.search("the is a", k=4)
        assert result == []


class TestBM25GetDocumentText:
    """Tests para extracción de texto de documentos."""

    def test_get_text_from_langchain_doc(self):
        adapter = BM25Adapter()
        doc = Mock()
        doc.page_content = "Hello world"
        assert adapter._get_document_text(doc) == "Hello world"

    def test_get_text_from_dict_with_page_content(self):
        adapter = BM25Adapter()
        doc = {"page_content": "Hello world"}
        assert adapter._get_document_text(doc) == "Hello world"

    def test_get_text_from_dict_with_content(self):
        adapter = BM25Adapter()
        doc = {"content": "Hello world"}
        assert adapter._get_document_text(doc) == "Hello world"

    def test_get_text_from_string(self):
        adapter = BM25Adapter()
        assert adapter._get_document_text("Hello world") == "Hello world"


class TestBM25Clear:
    """Tests para clear()."""

    def test_clear_empties_index(self):
        adapter = BM25Adapter()
        docs = [make_doc("Python"), make_doc("Java")]
        adapter.add_documents(docs)
        assert len(adapter._documents) == 2

        adapter.clear()
        assert adapter._documents == []
        assert adapter._tokenized_corpus == []
        assert adapter._bm25 is None


class TestBM25Stats:
    """Tests para get_stats()."""

    def test_stats_empty(self):
        adapter = BM25Adapter()
        stats = adapter.get_stats()
        assert stats["document_count"] == 0
        assert stats["available"] is False

    def test_stats_with_documents(self):
        adapter = BM25Adapter()
        adapter.add_documents([make_doc("Python programming")])
        stats = adapter.get_stats()
        assert stats["document_count"] == 1
        assert stats["available"] is True
