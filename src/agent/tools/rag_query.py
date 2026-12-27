"""RAG query tool — search indexed documents using the RAG system."""

from __future__ import annotations

from typing import Any

from src.agent.tools.base import BaseTool, ToolResult


class RagQueryTool(BaseTool):
    """Query indexed documents using semantic search + LLM."""

    @property
    def name(self) -> str:
        return "rag_query"

    @property
    def description(self) -> str:
        return (
            "Query indexed documents using RAG (Retrieval-Augmented Generation). "
            "Searches the document vector store for relevant context and "
            "generates an answer based on the retrieved documents. "
            "Use this when you need information from the indexed documents."
        )

    @property
    def input_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "question": {
                    "type": "string",
                    "description": "The question to ask about the indexed documents.",
                },
                "top_k": {
                    "type": "integer",
                    "description": "Number of documents to retrieve. Default: 5",
                    "default": 5,
                },
            },
            "required": ["question"],
        }

    def __init__(self, rag_service: Any) -> None:
        """Initialize with a RAGService instance.

        Args:
            rag_service: An instance of RAGService from the application layer.
        """
        self._rag = rag_service

    def execute(self, question: str, top_k: int = 5) -> ToolResult:
        try:
            result = self._rag.ask(question, top_k=top_k)

            answer = result.get("answer", "No answer generated")
            sources = result.get("source_documents", [])

            source_info = ""
            if sources:
                source_list = [f"  - {s.metadata.get('source', 'unknown')}" for s in sources]
                source_info = "\n\nSources:\n" + "\n".join(source_list)

            return ToolResult(
                success=True,
                output=f"{answer}{source_info}",
                metadata={"sources": [s.metadata for s in sources]},
            )

        except Exception as e:
            return ToolResult(
                success=False,
                output="",
                error=f"RAG query failed: {e}",
            )
