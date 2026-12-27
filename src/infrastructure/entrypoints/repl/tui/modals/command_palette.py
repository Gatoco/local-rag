"""Command palette modal - OpenCode/Crush-style with fuzzy search."""

import logging
from typing import Any

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Input, Static

logger = logging.getLogger(__name__)


def _fuzzy_score(query: str, text: str) -> int:
    """Simple fuzzy match score. Higher is better. 0 = no match."""
    if not query:
        return 1

    query_lower = query.lower()
    text_lower = text.lower()

    if query_lower == text_lower:
        return 1000

    if text_lower.startswith(query_lower):
        return 500

    if query_lower in text_lower:
        return 250

    q_idx = 0
    score = 0
    consecutive = 0
    for _i, char in enumerate(text_lower):
        if q_idx < len(query_lower) and char == query_lower[q_idx]:
            score += 10 + consecutive * 5
            consecutive += 1
            q_idx += 1
        else:
            consecutive = 0

    if q_idx == len(query_lower):
        return score
    return 0


def _highlight_match(text: str, query: str) -> str:
    """Highlight matched characters in text using Rich markup."""
    if not query:
        return text

    result = []
    query_lower = query.lower()
    text_lower = text.lower()
    q_idx = 0
    in_match = False

    for i, char in enumerate(text):
        if q_idx < len(query_lower) and i < len(text_lower) and text_lower[i] == query_lower[q_idx]:
            if not in_match:
                result.append("[reverse_plum]")
                in_match = True
            result.append(char)
            q_idx += 1
        else:
            if in_match:
                result.append("[/reverse_plum]")
                in_match = False
            result.append(char)

    if in_match:
        result.append("[/reverse_plum]")

    return "".join(result)


class CommandPalette(ModalScreen):
    """OpenCode/Crush-style command palette.

    Features:
    - Fuzzy search input
    - Categorized commands (Provider, Mode, Theme, RAG, Macros, Session)
    - Each item: title + description + keybind
    - Arrow keys navigation
    - Enter to execute
    - Esc to close
    """

    BINDINGS = [
        Binding("escape", "dismiss", "Close", show=False),
        Binding("up", "cursor_up", "Up", show=False),
        Binding("down", "cursor_down", "Down", show=False),
        Binding("enter", "execute", "Run", show=False),
        Binding("ctrl+n", "cursor_down", "Next", show=False),
        Binding("ctrl+p", "cursor_up", "Prev", show=False),
    ]

    DEFAULT_CSS = """
    CommandPalette {
        align: center middle;
        background: rgba(0, 0, 0, 150);
    }

    CommandPalette > #palette-root {
        width: 88;
        max-width: 95%;
        height: auto;
        max-height: 80%;
        background: #1e1e2e;
        border: thick #89dceb;
    }

    #palette-header {
        width: 100%;
        height: 1;
        padding: 0 2;
        background: #181825;
        color: #89dceb;
        text-style: bold;
    }

    #palette-input-container {
        width: 100%;
        height: 3;
        background: #181825;
        border-bottom: solid #313244;
        padding: 0 1;
    }

    #palette-input {
        width: 100%;
        background: transparent;
        border: none;
    }

    #palette-list {
        width: 100%;
        height: auto;
        max-height: 22;
        background: #1e1e2e;
    }

    .palette-category {
        width: 100%;
        height: 1;
        padding: 0 2;
        color: #89dceb;
        text-style: bold;
        background: #181825;
    }

    .palette-item {
        width: 100%;
        height: 1;
        padding: 0 0;
    }

    .palette-item.active {
        background: #89dceb;
    }

    .palette-item-row {
        width: 100%;
        height: 1;
    }

    .palette-item-title {
        width: 1fr;
        color: #cdd6f4;
        padding: 0 2;
    }

    .palette-item.active .palette-item-title {
        color: #1e1e2e;
        text-style: bold;
    }

    .palette-item-shortcut {
        width: auto;
        color: #6c7086;
        padding: 0 2;
    }

    .palette-item.active .palette-item-shortcut {
        color: #1e1e2e;
    }

    .palette-item-desc {
        width: 100%;
        height: 1;
        padding: 0 4;
        color: #6c7086;
    }

    .palette-item.active .palette-item-desc {
        color: #313244;
    }

    .palette-empty {
        width: 100%;
        height: 3;
        padding: 1 2;
        color: #6c7086;
        text-align: center;
    }

    #palette-footer {
        width: 100%;
        height: 1;
        padding: 0 2;
        background: #181825;
        border-top: solid #313244;
        color: #6c7086;
    }
    """

    COMMANDS: list[dict[str, Any]] = [
        {
            "id": "provider",
            "title": "Provider",
            "desc": "Switch cloud provider (minimax, groq, openai, etc.)",
            "category": "Configuration",
            "keybind": "cycle",
        },
        {
            "id": "apikey",
            "title": "API Key",
            "desc": "Configure API key for current provider",
            "category": "Configuration",
            "keybind": "input",
        },
        {
            "id": "mode",
            "title": "Toggle Mode",
            "desc": "Switch between local (LM Studio) and cloud mode",
            "category": "Configuration",
            "keybind": "toggle",
        },
        {
            "id": "theme",
            "title": "Theme",
            "desc": "Cycle through visual themes (dark, light, nord, dracula, minimal)",
            "category": "Configuration",
            "keybind": "cycle",
        },
        {
            "id": "rag",
            "title": "Toggle RAG",
            "desc": "Enable or disable retrieval-augmented generation",
            "category": "Configuration",
            "keybind": "toggle",
        },
        {
            "id": "index",
            "title": "Index File",
            "desc": "Index a file into the vector store (RAG)",
            "category": "Configuration",
            "keybind": "input",
        },
        {
            "id": "clear",
            "title": "Clear Chat",
            "desc": "Clear all messages from chat history",
            "category": "Session",
            "keybind": "ctrl+l",
        },
        {
            "id": "help",
            "title": "Help",
            "desc": "Show keybindings and command list",
            "category": "Session",
            "keybind": "?",
        },
        {
            "id": "logs",
            "title": "Open Logs",
            "desc": "Show path to current session log file",
            "category": "Session",
            "keybind": "",
        },
        {
            "id": "macros",
            "title": "Macros",
            "desc": "List all text macros (snippets)",
            "category": "Macros",
            "keybind": "list",
        },
        {
            "id": "macro-add",
            "title": "Add Macro",
            "desc": "Create a new text shortcut",
            "category": "Macros",
            "keybind": "input",
        },
        {
            "id": "quit",
            "title": "Quit",
            "desc": "Exit the application",
            "category": "Session",
            "keybind": "ctrl+q",
        },
    ]

    def __init__(self, app, **kwargs):
        super().__init__(**kwargs)
        self._app = app
        self._selected_index = 0
        self._filtered_commands: list[dict[str, Any]] = []
        self._query: str = ""

    def compose(self) -> ComposeResult:
        with Container(id="palette-root"):
            yield Static(
                "⚙  Commands                              [dim]esc close[/dim]",
                id="palette-header",
            )
            with Container(id="palette-input-container"):
                yield Input(placeholder="Type to filter commands...", id="palette-input")
            with VerticalScroll(id="palette-list"):
                yield Vertical(id="palette-items")
            yield Static(
                "[bold]⏎[/bold] execute  "
                "[bold]↑↓[/bold] navigate  "
                "[bold]esc[/bold] close",
                id="palette-footer",
            )

    def on_mount(self) -> None:
        """Focus the search input and render initial list."""
        self._render_commands()
        self.query_one("#palette-input", Input).focus()

    def on_input_changed(self, event: Input.Changed) -> None:
        """Filter commands as the user types."""
        self._query = event.value
        self._selected_index = 0
        self._render_commands()

    def _get_filtered_commands(self) -> list[dict[str, Any]]:
        """Filter and sort commands by fuzzy match score."""
        if not self._query:
            return list(self.COMMANDS)

        scored = []
        for cmd in self.COMMANDS:
            title_score = _fuzzy_score(self._query, cmd["title"])
            cat_score = _fuzzy_score(self._query, cmd["category"]) // 2
            desc_score = _fuzzy_score(self._query, cmd["desc"]) // 3
            total = title_score * 2 + cat_score + desc_score
            if total > 0:
                scored.append((total, cmd))

        scored.sort(key=lambda x: -x[0])
        return [cmd for _, cmd in scored]

    def _render_commands(self) -> None:
        """Render the command list, grouped by category."""
        container = self.query_one("#palette-items", Vertical)
        container.remove_children()

        filtered = self._get_filtered_commands()
        self._filtered_commands = filtered

        if not filtered:
            container.mount(Static("[dim]No commands found[/dim]", classes="palette-empty"))
            return

        current_category = None
        visible_index = 0
        for cmd in filtered:
            if cmd["category"] != current_category:
                current_category = cmd["category"]
                container.mount(
                    Static(f"  {current_category.upper()}", classes="palette-category")
                )

            is_active = visible_index == self._selected_index
            title = cmd["title"]
            desc = cmd["desc"]
            keybind = cmd.get("keybind", "")

            title_display = _highlight_match(title, self._query)

            item = Container(classes=f"palette-item {'active' if is_active else ''}")
            with Horizontal(classes="palette-item-row"):
                title_widget = Static(
                    f"  {title_display}",
                    classes="palette-item-title",
                )
                shortcut_widget = Static(
                    f"{keybind}" if keybind else "",
                    classes="palette-item-shortcut",
                )
                item.mount(title_widget)
                item.mount(shortcut_widget)
            container.mount(item)

            if cmd.get("desc"):
                desc_widget = Static(
                    f"  [dim]{desc}[/dim]",
                    classes=f"palette-item-desc {'active' if is_active else ''}",
                )
                container.mount(desc_widget)

            visible_index += 1

    def action_cursor_up(self) -> None:
        if self._selected_index > 0:
            self._selected_index -= 1
            self._render_commands()

    def action_cursor_down(self) -> None:
        if self._selected_index < len(self._filtered_commands) - 1:
            self._selected_index += 1
            self._render_commands()

    def action_execute(self) -> None:
        if not self._filtered_commands:
            return
        cmd = self._filtered_commands[self._selected_index]
        self._execute_action(cmd["id"])
        self.dismiss()

    def _execute_action(self, action_id: str) -> None:
        """Execute the selected action."""

        from ...session import get_session_manager
        from ..session_log import log_event

        session = get_session_manager()
        state = session.get_state()

        msg_list = None
        try:
            screen = self.app.screen
            if hasattr(screen, "query_one"):
                msg_list = screen.query_one("#message-list")
        except LookupError:
            pass
        except Exception:
            pass

        log_event("palette_action", action=action_id)

        if action_id == "provider":
            providers = [
                ("minimax", "MINIMAX_API_KEY", "MiniMax (default)"),
                ("groq", "GROQ_API_KEY", "Groq (fast)"),
                ("openai", "OPENAI_API_KEY", "OpenAI"),
                ("anthropic", "ANTHROPIC_API_KEY", "Anthropic"),
                ("google", "GOOGLE_API_KEY", "Google Gemini"),
                ("deepseek", "DEEPSEEK_API_KEY", "DeepSeek"),
            ]
            current_idx = 0
            for i, (p, _, _) in enumerate(providers):
                if p == state.provider:
                    current_idx = i
                    break
            new_provider = providers[(current_idx + 1) % len(providers)][0]
            session.update_state(provider=new_provider)
            self._app._llm_adapter = None
            self._app._local_llm_adapter = None
            if msg_list:
                msg_list.add_system_message(
                    f"[green]✓ Provider: [bold]{new_provider}[/bold][/green]"
                )

        elif action_id == "apikey":
            if msg_list:
                msg_list.add_system_message(
                    "[cyan]Para configurar API key, escribe: /apikey <tu_key>[/cyan]\n"
                    "[dim]O edita el archivo .env con la variable de entorno correspondiente.[/dim]"
                )

        elif action_id == "mode":
            new_mode = "local" if state.mode == "cloud" else "cloud"
            session.update_state(mode=new_mode)
            self._app._llm_adapter = None
            self._app._local_llm_adapter = None
            if msg_list:
                color = "green" if new_mode == "local" else "cyan"
                msg_list.add_system_message(
                    f"[{color}]✓ Mode: [bold]{new_mode}[/bold][/{color}]"
                )

        elif action_id == "theme":
            themes = ["dark", "light", "nord", "dracula", "minimal"]
            current_idx = themes.index(state.theme) if state.theme in themes else 0
            new_theme = themes[(current_idx + 1) % len(themes)]
            session.update_state(theme=new_theme)
            self.app.theme = new_theme
            if msg_list:
                msg_list.add_system_message(f"[green]✓ Theme: [bold]{new_theme}[/bold][/green]")

        elif action_id == "rag":
            new_val = not state.rag_enabled
            session.update_state(rag_enabled=new_val)
            if msg_list:
                status = "[green]ON[/green]" if new_val else "[yellow]OFF[/yellow]"
                msg_list.add_system_message(f"✓ RAG: {status}")

        elif action_id == "index":
            if msg_list:
                msg_list.add_system_message(
                    "[cyan]Usage: /index <file_path>[/cyan]\n"
                    "[dim]Example: /index ~/Documents/notes.md[/dim]"
                )

        elif action_id == "clear":
            if msg_list:
                msg_list.clear_messages()
            session.clear_messages()

        elif action_id == "help":
            if msg_list:
                msg_list.add_system_message(
                    "[bold cyan]Keybindings:[/bold cyan]\n"
                    "  Ctrl+P     - Open this command palette\n"
                    "  Ctrl+L     - Clear chat\n"
                    "  Ctrl+Q     - Quit\n"
                    "  Ctrl+Shift+X - Toggle changes panel\n"
                    "  ESC        - 1st: interrupt / 2nd: quit\n"
                    "  ↑↓         - Navigate / history\n"
                    "\n[bold cyan]Slash commands (in chat):[/bold cyan]\n"
                    "  /apikey <key>   - Set API key for current provider\n"
                    "  /index <file>   - Index file into RAG\n"
                    "  /explain, /review, /test, /doc... - Macros\n"
                    "  /macro [list|add|remove|reset]\n"
                    "\n[bold cyan]Macros:[/bold cyan] /explain, /review, /test, /doc, /fix,\n"
                    "  /optimize, /refactor, /commit, /pr"
                )

        elif action_id == "logs":
            from ..session_log import get_session_log_file
            log_file = get_session_log_file()
            if log_file:
                if msg_list:
                    msg_list.add_system_message(
                        f"[cyan]Current session log:[/cyan]\n  [dim]{log_file}[/dim]"
                    )
            else:
                if msg_list:
                    msg_list.add_system_message("[yellow]No log file available[/yellow]")

        elif action_id == "macros":
            from ..macros import get_macro_manager
            manager = get_macro_manager()
            macros = manager.list_all()
            if msg_list:
                lines = ["[bold cyan]Available macros:[/bold cyan]"]
                for name, value in list(macros.items())[:15]:
                    preview = value[:60] + "..." if len(value) > 60 else value
                    lines.append(f"  [bold]{name}[/bold] → [dim]{preview}[/dim]")
                lines.append("\n[dim]Tip: Type the macro name in chat to expand it.[/dim]")
                msg_list.add_system_message("\n".join(lines))

        elif action_id == "macro-add":
            if msg_list:
                msg_list.add_system_message(
                    "[cyan]Usage: /macro add <name> <text>[/cyan]\n"
                    "[dim]Example: /macro add /greet Hello, how can I help?[/dim]"
                )

        elif action_id == "quit":
            self._exit_reason = "user_quit"
            self.app.exit()


class ProviderPalette(CommandPalette):
    """Alias for backwards compatibility."""

    def on_mount(self) -> None:
        self._render_commands()
        self.query_one("#palette-input", Input).focus()
