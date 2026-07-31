"""Main Textual Application for Local-RAG Chat TUI."""

from typing import Any

from textual.app import App
from textual.binding import Binding

from ..session import SessionState, get_session_manager
from .screens import ChatScreen


class LocalRAGApp(App):
    """Main Textual application for Local-RAG Chat TUI.

    Similar to OpenCode, Claude CLI, or Crush.
    """

    CSS_PATH = "styles/chat.tcss"
    TITLE = "LOCAL-RAG"

    ENABLE_COMMAND_PALETTE = False

    BINDINGS = [
        Binding("ctrl+q", "quit", "Quit", show=False),
    ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._session = get_session_manager()
        self._state = self._session.get_state()
        self._doc_store = None
        self._loader_adapter = None
        self._llm_adapter = None
        self._local_llm_adapter = None
        self._agent_orchestrator = None
        self._agent_mode = False  # False = chat, True = agent
        self._agent_approval_callback = None
        # NOTE: API keys stored in plain text in memory during session.
        # This is a security trade-off for convenience. In production,
        # consider hashing or using a secure vault.
        self._session_api_keys: dict[str, str] = {}
        self._exit_reason: str = "user_exit"

    async def _on_close(self) -> None:
        """Called when the app is closing - finalize session log."""

        from .session_log import finalize_session, get_session_log_file

        log_file = get_session_log_file()
        summary = finalize_session(reason=self._exit_reason)

        if log_file:
            print(f"\n[Session log] {log_file}")
        if summary:
            print(f"[Session summary] {summary}")

        await super()._on_close()

    async def action_quit(self) -> None:
        """Quit action - ensures session is saved."""
        self._exit_reason = "user_quit"
        await super().action_quit()

    def on_mount(self) -> None:
        """Initialize app on mount - lazy load heavy components."""
        self.push_screen(ChatScreen())
        self.run_worker(self._init_rag_components_background, exclusive=True, thread=True)

    async def _init_rag_components_background(self) -> None:
        """Load heavy RAG components in background (embeddings, ChromaDB).

        This runs AFTER the UI is shown so the user sees the interface immediately.
        """
        from .session_log import log_error, log_event

        try:
            from pathlib import Path

            from src.infrastructure.adapters.chromadb_adapter import ChromaDBAdapter
            from src.infrastructure.adapters.hf_embedding_adapter import HFEmbeddingAdapter
            from src.infrastructure.adapters.langchain_loader_adapter import (
                LangChainLoaderAdapter,
            )
            from src.infrastructure.config import (
                get_embedding_model,
                load_config,
            )

            load_config()
            embedding_model_name = get_embedding_model()
            embedding_adapter = HFEmbeddingAdapter(model_name=embedding_model_name)

            chroma_db_dir = str(Path(__file__).parent.parent.parent.parent.parent.parent / "chroma_db")
            self._doc_store = ChromaDBAdapter(
                embedding_port=embedding_adapter,
                persist_directory=chroma_db_dir,
                collection_name="local_rag_docs",
            )

            self._loader_adapter = LangChainLoaderAdapter(
                chunk_size=1000,
                chunk_overlap=150,
            )

            self._session.update_state(docs_count=self._doc_store.count())
            log_event("rag_components_loaded")

            try:
                screen = self.screen
                if hasattr(screen, "query_one"):
                    msg_list = screen.query_one("#message-list")
                    msg_list.add_system_message("[dim]✓ RAG components loaded (embeddings ready)[/dim]")
            except LookupError:
                pass
            except Exception:
                pass

        except Exception as e:
            log_error(f"Failed to load RAG components: {e}")
            try:
                screen = self.screen
                if hasattr(screen, "query_one"):
                    msg_list = screen.query_one("#message-list")
                    msg_list.add_system_message(
                        f"[yellow]⚠ RAG components failed to load: {e}[/yellow]\n"
                        f"[dim]You can still chat without RAG context.[/dim]"
                    )
            except LookupError:
                pass
            except Exception:
                pass

    def get_doc_store(self):
        """Get document store instance."""
        return self._doc_store

    def get_loader_adapter(self):
        """Get document loader adapter instance."""
        return self._loader_adapter

    async def ask_streaming(self, question: str) -> dict[str, Any]:
        """Process a query with streaming response.

        Returns:
            dict with 'content' and optional 'sources'
        """
        from .session_log import log_event

        state = self._session.get_state()
        sources = []

        if state.rag_enabled and self._doc_store:
            context, sources = await self._build_rag_context(question, state.rag_top_k)

            if context:
                full_prompt = f"""Contexto de documentos:
{context}

Pregunta: {question}

Responde de forma directa, sin bloques de pensamiento. Usa SOLO la información del contexto. Si no hay suficiente información, di 'No tengo información suficiente en los documentos'."""

                content = self._stream_generate(full_prompt, state)
                return {"content": content, "sources": sources}

            else:
                content = self._stream_generate(question, state)
                return {"content": content, "sources": []}
        else:
            if state.rag_enabled and not self._doc_store:
                log_event("rag_not_ready_yet")
            content = self._stream_generate(question, state)
            return {"content": content, "sources": []}

    async def _build_rag_context(self, question: str, k: int) -> tuple[str, list[str]]:
        """Build RAG context using ChromaDB doc_store."""
        if not self._doc_store:
            return "", []

        try:
            is_comparative = any(
                kw in question.lower()
                for kw in [
                    "mas importante", "mejor", "diferencia", "compar", "vs", "versus",
                    "heaviest", "tallest", "best", "worst", "most", "least",
                ]
            )
            k = 15 if is_comparative else k

            results = self._doc_store.search_similar(question, k=k)

            context_parts = []
            sources = []
            for doc in results:
                if hasattr(doc, 'page_content'):
                    content = doc.page_content[:1500]
                    context_parts.append(content)
                    meta = getattr(doc, 'metadata', {})
                    source = meta.get("source", "unknown") if meta else "unknown"
                    sources.append(source)
                elif hasattr(doc, 'page_content_str'):
                    content = str(doc.page_content_str)[:1500]
                    context_parts.append(content)
                    sources.append("unknown")

            return "\n\n".join(context_parts), sources

        except (ValueError, TypeError, LookupError):
            return "", []
        except Exception:
            return "", []

    def _stream_generate(self, prompt: str, state: SessionState) -> str:
        """Generate streaming response from LLM (synchronous)."""
        adapter = self._get_adapter(state)

        if adapter is None:
            return "Error: No LLM adapter available. Use /mode to select local or cloud."

        full_response = ""

        try:
            for token in adapter.generate_stream(prompt, max_tokens=1024):
                full_response += token
            return full_response
        except (ValueError, TypeError) as e:
            return f"\nError: Invalid input for generation: {e}"
        except Exception as e:
            return f"\nError generating response: {e}"

    def _get_adapter(self, state: SessionState):
        """Get or create LLM adapter based on mode."""
        from ..adapters.factory import get_llm_adapter

        if state.mode == "local":
            if self._local_llm_adapter is None:
                self._local_llm_adapter = get_llm_adapter("local")
            return self._local_llm_adapter
        else:
            if self._llm_adapter is None:
                api_key = self.get_current_api_key()
                self._llm_adapter = get_llm_adapter("cloud", state.provider, state.model, api_key)
            return self._llm_adapter

    def set_mode(self, mode: str) -> None:
        """Set mode (local/cloud)."""
        self._session.update_state(mode=mode)
        self._llm_adapter = None
        self._local_llm_adapter = None

    def set_provider(self, provider: str) -> None:
        """Set cloud provider."""
        self._session.update_state(provider=provider)
        self._llm_adapter = None

    def set_model(self, model: str) -> None:
        """Set model."""
        self._session.update_state(model=model)
        self._llm_adapter = None

    def set_rag_enabled(self, enabled: bool) -> None:
        """Set RAG enabled."""
        self._session.update_state(rag_enabled=enabled)

    def set_rag_top_k(self, k: int) -> None:
        """Set RAG top_k."""
        self._session.update_state(rag_top_k=k)

    def update_docs_count(self, count: int) -> None:
        """Update document count."""
        self._session.update_state(docs_count=count)

    def get_current_api_key(self) -> str | None:
        """Get API key for current provider from session or .env."""
        from src.infrastructure.config import get_api_key, load_config

        load_config()
        provider = self._state.provider if self._state else "minimax"

        if provider in self._session_api_keys:
            return self._session_api_keys[provider]

        return get_api_key(provider)

    def set_session_api_key(self, provider: str, api_key: str) -> bool:
        """Store API key for provider in session memory."""
        try:
            self._session_api_keys[provider] = api_key
            self._llm_adapter = None
            self._agent_orchestrator = None  # Reset agent
            return True
        except (ValueError, TypeError):
            return False
        except Exception:
            return False

    # ============ Agent Mode ============

    def get_agent(self):
        """Get or create the agent orchestrator."""
        if self._agent_orchestrator is None:
            self._init_agent()
        return self._agent_orchestrator

    def set_agent_mode(self, enabled: bool) -> None:
        """Toggle agent mode."""
        self._agent_mode = enabled
        if enabled and self._agent_orchestrator is None:
            self._init_agent()

    def is_agent_mode(self) -> bool:
        """Check if agent mode is enabled."""
        return self._agent_mode

    def _init_agent(self) -> None:
        """Initialize the agent orchestrator with tools."""
        from pathlib import Path

        from src.agent import AgentOrchestrator, ToolRegistry
        from src.agent.tools import (
            BashTool,
            EditFileTool,
            GitOpsTool,
            GlobTool,
            QuestionTool,
            ReadFileTool,
            SearchCodeTool,
            WebFetchTool,
            WriteFileTool,
        )

        workspace = str(Path(__file__).parent.parent.parent.parent.parent.parent)

        registry = ToolRegistry()
        registry.register(ReadFileTool(workspace))
        registry.register(GlobTool(workspace))
        registry.register(SearchCodeTool(workspace))
        registry.register(QuestionTool())
        registry.register(GitOpsTool(workspace))
        registry.register(WebFetchTool())

        # Only register write/bash tools in build mode (not plan mode)
        state = self._session.get_state()
        work_mode = state.work_mode if state else "build"

        if work_mode != "plan":
            registry.register(WriteFileTool(workspace))
            registry.register(EditFileTool(workspace))
            registry.register(BashTool(workspace))

        # Add RAG tool if doc_store is available
        if self._doc_store:
            from src.agent.tools import RagQueryTool
            from src.application.services.rag_service import RAGService
            from src.infrastructure.adapters.langchain_rag_adapter import LangChainRAGAdapter

            llm = self._get_adapter(self._session.get_state())
            if llm:
                chain = LangChainRAGAdapter(
                    llm_adapter=llm,
                    doc_store=self._doc_store,
                    prompt_template="Context: {context}\n\nQuestion: {input}",
                )
                rag_service = RAGService(
                    chain=chain,
                    doc_store_adapter=self._doc_store,
                    loader_adapter=self._loader_adapter,
                )
                registry.register(RagQueryTool(rag_service))

        self._agent_orchestrator = AgentOrchestrator(
            llm=self._get_adapter(self._session.get_state()),
            tools=registry,
            workspace=workspace,
            approval_callback=self._agent_approval_callback,
        )

    def rebuild_agent(self) -> None:
        """Rebuild the agent (e.g. after switching plan/build mode)."""
        self._agent_orchestrator = None
        if self._agent_mode:
            self._init_agent()

    def set_agent_approval_callback(self, callback) -> None:
        """Set callback for bash command approval."""
        self._agent_approval_callback = callback
        if self._agent_orchestrator:
            self._agent_orchestrator._approval_callback = callback
