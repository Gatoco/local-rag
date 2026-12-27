"""Web fetch tool — fetch content from URLs."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from src.agent.tools.base import BaseTool, ToolResult


class WebFetchTool(BaseTool):
    """Fetch content from a URL."""

    @property
    def name(self) -> str:
        return "web_fetch"

    @property
    def description(self) -> str:
        return (
            "Fetch the content of a web page. Returns the text content "
            "with HTML stripped. Useful for reading documentation, "
            "checking APIs, or getting information from the web."
        )

    @property
    def input_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "The URL to fetch (must be http or https).",
                },
                "max_length": {
                    "type": "integer",
                    "description": "Max characters to return. Default: 3000",
                    "default": 3000,
                },
            },
            "required": ["url"],
        }

    def execute(self, url: str, max_length: int = 3000) -> ToolResult:
        # Validate URL
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return ToolResult(
                success=False,
                output="",
                error=f"Invalid URL scheme: {parsed.scheme}. Only http/https allowed.",
            )

        try:
            import httpx

            with httpx.Client(timeout=30, follow_redirects=True) as client:
                response = client.get(url)
                response.raise_for_status()
                content_type = response.headers.get("content-type", "")

                if "text/html" in content_type:
                    text = _html_to_text(response.text)
                else:
                    text = response.text

                if len(text) > max_length:
                    text = text[:max_length] + "\n... (truncated)"

                return ToolResult(
                    success=True,
                    output=text,
                    metadata={
                        "url": url,
                        "status": response.status_code,
                        "content_type": content_type,
                    },
                )

        except Exception as e:
            return ToolResult(success=False, output="", error=f"Fetch failed: {e}")


def _html_to_text(html: str) -> str:
    """Strip HTML tags and extract text content."""
    # Remove script and style
    html = re.sub(r"<script[^>]*>.*?</script>", "", html, flags=re.DOTALL | re.IGNORECASE)
    html = re.sub(r"<style[^>]*>.*?</style>", "", html, flags=re.DOTALL | re.IGNORECASE)
    # Remove tags
    text = re.sub(r"<[^>]+>", " ", html)
    # Collapse whitespace
    text = re.sub(r"\s+", " ", text).strip()
    return text
