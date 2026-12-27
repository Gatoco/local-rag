"""AgentOrchestrator — ReAct loop: think → act → observe → repeat.

The agent receives a user message, sends it to the LLM with available tools,
and executes tool calls until the LLM produces a final answer.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Generator
from dataclasses import dataclass, field
from typing import Any

from src.agent.memory import AgentMemory
from src.agent.tool_registry import ToolRegistry


logger = logging.getLogger(__name__)

MAX_STEPS = 25
MAX_TOOL_OUTPUT_CHARS = 4000


@dataclass
class AgentEvent:
    """An event emitted during the agent loop for UI streaming."""

    type: str  # "thought", "tool_call", "tool_result", "answer", "error", "step"
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)


class AgentOrchestrator:
    """Orchestrates the agent loop using an LLM and a tool registry.

    The LLM is given a system prompt describing all available tools.
    It responds with JSON: either a tool call or a final answer.

    Example:
        registry = ToolRegistry()
        registry.register(ReadFileTool())
        registry.register(BashTool())

        orchestrator = AgentOrchestrator(
            llm=llm_adapter,
            tools=registry,
            workspace="/path/to/project",
            approval_callback=my_approval_fn,
        )

        for event in orchestrator.run("find the bug in auth.py"):
            print(f"[{event.type}] {event.content}")
    """

    SYSTEM_PROMPT_TEMPLATE = """\
You are an autonomous AI agent with access to tools. You think step by step \
and use tools to accomplish tasks for the user.

## Workspace
{workspace}

## Available Tools

{tools_prompt}

## Response Format

You MUST respond with valid JSON. No markdown, no extra text, just JSON.

To call a tool:
{{"thought": "your step-by-step reasoning", "tool": "tool_name", "args": {{"param": "value"}}}}

To give your final answer:
{{"answer": "your final response to the user"}}

## Rules
- Think step by step before acting.
- Use tools to gather information before answering.
- If a tool fails, try a different approach.
- If you need to ask the user something, use the question tool.
- Be concise in your thoughts. Be thorough in your final answer.
- NEVER make up information. Use tools to verify.
- If you need to run a command, use the bash tool. Each command requires user approval.
"""

    def __init__(
        self,
        llm,
        tools: ToolRegistry,
        workspace: str = ".",
        max_steps: int = MAX_STEPS,
        memory: AgentMemory | None = None,
        approval_callback: Any | None = None,
    ) -> None:
        self.llm = llm
        self.tools = tools
        self.workspace = workspace
        self.max_steps = max_steps
        self.memory = memory or AgentMemory()
        self._approval_callback = approval_callback

    def run(self, user_message: str) -> Generator[AgentEvent, None, None]:
        """Run the agent loop. Yields events for UI streaming.

        Args:
            user_message: The user's request.

        Yields:
            AgentEvent objects for each step of the agent's reasoning.
        """
        self.memory.add("user", user_message)
        yield AgentEvent(type="step", content=f"Step 0/{self.max_steps}")

        for step in range(1, self.max_steps + 1):
            yield AgentEvent(
                type="step",
                content=f"Step {step}/{self.max_steps}",
                metadata={"step": step},
            )

            # Build prompt
            prompt = self._build_prompt()

            # Call LLM
            try:
                response = self._call_llm(prompt)
            except Exception as e:
                error_msg = f"LLM call failed: {e}"
                logger.error(error_msg)
                yield AgentEvent(type="error", content=error_msg)
                return

            # Parse response
            parsed = self._parse_response(response)
            if parsed is None:
                yield AgentEvent(
                    type="error",
                    content=f"Failed to parse LLM response as JSON. Raw: {response[:500]}",
                )
                return

            # Final answer
            if "answer" in parsed:
                answer = parsed["answer"]
                self.memory.add("assistant", answer)
                yield AgentEvent(type="answer", content=answer)
                return

            # Tool call
            if "tool" in parsed:
                tool_name = parsed["tool"]
                tool_args = parsed.get("args", {})
                thought = parsed.get("thought", "")

                if thought:
                    yield AgentEvent(type="thought", content=thought)

                yield AgentEvent(
                    type="tool_call",
                    content=f"{tool_name}({json.dumps(tool_args, ensure_ascii=False)})",
                    metadata={"tool": tool_name, "args": tool_args},
                )

                # Approval flow for bash commands
                if tool_name == "bash" and self._approval_callback:
                    approved = self._approval_callback(
                        command=tool_args.get("command", ""),
                        description=tool_args.get("description", ""),
                    )
                    if not approved:
                        output = "User denied this command."
                        yield AgentEvent(
                            type="tool_result",
                            content="[denied]",
                            metadata={"tool": tool_name, "success": False, "denied": True},
                        )
                        self.memory.add("tool", output, tool_name=tool_name, success=False)
                        continue

                # Execute tool
                result = self.tools.execute(tool_name, **tool_args)

                # Truncate long outputs
                output = result["output"]
                if len(output) > MAX_TOOL_OUTPUT_CHARS:
                    output = output[:MAX_TOOL_OUTPUT_CHARS] + "\n... (truncated)"

                if result["error"]:
                    output += f"\nError: {result['error']}"

                yield AgentEvent(
                    type="tool_result",
                    content=output[:2000] + ("..." if len(output) > 2000 else ""),
                    metadata={
                        "tool": tool_name,
                        "success": result["success"],
                        "full_output": output,
                    },
                )

                # Add to memory
                self.memory.add(
                    "tool",
                    output,
                    tool_name=tool_name,
                    success=result["success"],
                )
                continue

            # Unexpected format
            yield AgentEvent(
                type="error",
                content=f"Unexpected JSON format: {list(parsed.keys())}",
            )
            return

        # Max steps reached
        yield AgentEvent(
            type="error",
            content=f"Max steps ({self.max_steps}) reached without a final answer.",
        )

    def _build_prompt(self) -> str:
        """Build the full prompt for the LLM."""
        system = self.SYSTEM_PROMPT_TEMPLATE.format(
            workspace=self.workspace,
            tools_prompt=self.tools.to_prompt(),
        )

        history = self.memory.format_for_prompt(max_entries=20)

        return f"{system}\n\n## Conversation History\n\n{history}\n\n## Your Response\n"

    def _call_llm(self, prompt: str) -> str:
        """Call the LLM and return the response text."""
        # Try streaming first
        if hasattr(self.llm, "generate_stream"):
            chunks = []
            for chunk in self.llm.generate_stream(prompt, max_tokens=2048):
                chunks.append(chunk)
            return "".join(chunks)
        else:
            return self.llm.generate_response(prompt)

    def _parse_response(self, text: str) -> dict[str, Any] | None:
        """Parse the LLM response as JSON.

        Handles cases where the LLM wraps JSON in markdown code blocks
        or adds extra text around the JSON.
        """
        # Try direct parse
        text = text.strip()
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        # Try extracting JSON from markdown code block
        json_match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", text, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(1).strip())
            except json.JSONDecodeError:
                pass

        # Try finding the first { ... } block
        brace_match = re.search(r"\{.*\}", text, re.DOTALL)
        if brace_match:
            try:
                return json.loads(brace_match.group(0))
            except json.JSONDecodeError:
                pass

        return None
