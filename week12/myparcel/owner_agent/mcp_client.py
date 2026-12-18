"""Async MCP stdio client adapter for the MyParcelOps server.

The agent talks to tools through a small protocol so tests can substitute an
in-memory fake session. The real implementation launches ``mcp_server/server.py``
as a subprocess over stdio (JSON-RPC) and reads tool schemas from the server.
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

PROJECT_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]

    def to_openai_tool(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.input_schema or {"type": "object", "properties": {}},
            },
        }


class ToolSession(Protocol):
    async def list_tools(self) -> list[ToolSpec]: ...

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> str: ...


class ToolClient(Protocol):
    def session(self) -> AsyncIterator[ToolSession]: ...


class McpToolSession:
    """Wraps an initialized ``mcp.ClientSession``."""

    def __init__(self, session: Any) -> None:
        self._session = session

    async def list_tools(self) -> list[ToolSpec]:
        result = await self._session.list_tools()
        specs: list[ToolSpec] = []
        for tool in result.tools:
            specs.append(
                ToolSpec(
                    name=tool.name,
                    description=tool.description or "",
                    input_schema=dict(tool.inputSchema or {}),
                )
            )
        return specs

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> str:
        result = await self._session.call_tool(name, arguments=arguments)
        structured = getattr(result, "structuredContent", None)
        if isinstance(structured, dict):
            # FastMCP wraps list results as {"result": [...]}; dict results are
            # returned as-is. Unwrap so the model sees one clean JSON document.
            if set(structured.keys()) == {"result"}:
                structured = structured["result"]
            return json.dumps(structured, ensure_ascii=False)
        parts: list[str] = []
        for item in result.content or []:
            text = getattr(item, "text", None)
            if isinstance(text, str):
                parts.append(text)
        if parts:
            return "\n".join(parts)
        return json.dumps({"status": "ok"})


class McpToolClient:
    """Launches the MyParcelOps MCP server over stdio for one session."""

    def __init__(
        self,
        command: str | None = None,
        args: list[str] | None = None,
        env: dict[str, str] | None = None,
    ) -> None:
        self.command = command or sys.executable
        self.args = args or [str(PROJECT_ROOT / "mcp_server" / "server.py")]
        self.env = dict(os.environ) if env is None else dict(env)

    @asynccontextmanager
    async def _open(self) -> AsyncIterator[ToolSession]:
        try:
            from mcp import ClientSession, StdioServerParameters
            from mcp.client.stdio import stdio_client
        except ImportError as exc:  # pragma: no cover - dependency is installed with the backend
            raise RuntimeError(
                "The 'mcp' package is required for the MyParcelOps MCP client."
            ) from exc
        parameters = StdioServerParameters(
            command=self.command,
            args=self.args,
            env=self.env,
        )
        async with (
            stdio_client(parameters) as (read_stream, write_stream),
            ClientSession(read_stream, write_stream) as session,
        ):
            await session.initialize()
            yield McpToolSession(session)

    def session(self) -> AsyncIterator[ToolSession]:
        return self._open()
