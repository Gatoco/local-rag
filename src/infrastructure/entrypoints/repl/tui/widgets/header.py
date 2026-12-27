"""Header widget for Chat TUI."""

from textual.message import Message
from textual.reactive import reactive
from textual.widgets import Static


class Header(Message):
    """Header update message."""
    pass


class HeaderWidget(Static):
    """Fixed header showing mode, provider, RAG status, and docs count."""

    mode = reactive("cloud")
    provider = reactive("minimax")
    model = reactive("MiniMax-M2.7")
    rag_enabled = reactive(True)
    docs_count = reactive(0)
    local_model = reactive("none")
    work_mode = reactive("plan")
    input_tokens = reactive(0)
    output_tokens = reactive(0)

    def compose(self):
        yield Static(id="header-content")

    def render(self) -> str:
        mode_text = "LOCAL" if self.mode == "local" else "CLOUD"
        rag_text = "RAG: ON" if self.rag_enabled else "RAG: OFF"
        work_text = "[PLan]" if self.work_mode == "plan" else "[BUILD]"
        tokens_text = f"in:{self.input_tokens:,} out:{self.output_tokens:,}"

        if self.mode == "local":
            display_provider = self.local_model.split("/")[-1] if self.local_model else "none"
        else:
            display_provider = self.provider

        docs_text = f"{self.docs_count:,}"

        return f"  ● LOCAL-RAG   {work_text}   [{mode_text}]   [{rag_text}]   {display_provider}   docs:{docs_text}   {tokens_text}"

    def watch_mode(self) -> None:
        self.refresh()

    def watch_provider(self) -> None:
        self.refresh()

    def watch_model(self) -> None:
        self.refresh()

    def watch_rag_enabled(self) -> None:
        self.refresh()

    def watch_docs_count(self) -> None:
        self.refresh()

    def watch_local_model(self) -> None:
        self.refresh()

    def watch_work_mode(self) -> None:
        self.refresh()

    def watch_input_tokens(self) -> None:
        self.refresh()

    def watch_output_tokens(self) -> None:
        self.refresh()

    def update_status(
        self,
        mode: str | None = None,
        provider: str | None = None,
        model: str | None = None,
        rag_enabled: bool | None = None,
        docs_count: int | None = None,
        local_model: str | None = None,
        work_mode: str | None = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
    ) -> None:
        """Update status fields."""
        if mode is not None:
            self.mode = mode
        if provider is not None:
            self.provider = provider
        if model is not None:
            self.model = model
        if rag_enabled is not None:
            self.rag_enabled = rag_enabled
        if docs_count is not None:
            self.docs_count = docs_count
        if local_model is not None:
            self.local_model = local_model
        if work_mode is not None:
            self.work_mode = work_mode
        if input_tokens is not None:
            self.input_tokens = input_tokens
        if output_tokens is not None:
            self.output_tokens = output_tokens
