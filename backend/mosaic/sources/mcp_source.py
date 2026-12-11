"""Plug any MCP server in as a Mosaic source, with no Python.

Describe it in `mcp_sources.toml` (see mcp_sources.example.toml):

    [[source]]
    name = "robinhood"
    kind = "positions"                 # any DataKind value
    url = "https://example.com/mcp"    # streamable HTTP server, or:
    # command = ["npx", "-y", "some-mcp-server"]   # local stdio server
    tool = "get_positions"
    args = { account = "main" }        # "{symbol}" anywhere in a value is replaced
    rows_path = "positions"            # where the list of rows lives in the tool's JSON result
    symbol_field = "symbol"            # optional: keep only rows for the requested symbol
    [source.columns]                   # optional: rename tool fields to Mosaic's column names
    average_buy_price = "avg_entry"
    quantity = "qty"

Mosaic calls the tool you name and nothing else. For a brokerage server, name a read-only tool.
"""

from __future__ import annotations

import json
import tomllib
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable

import pandas as pd

from mosaic.models import DataKind
from mosaic.sources.base import Source

ToolCaller = Callable[[str, dict], Awaitable[Any]]


@dataclass
class MCPSourceSpec:
    name: str
    kind: DataKind
    tool: str
    url: str | None = None
    command: list[str] | None = None
    headers: dict[str, str] = field(default_factory=dict)
    env: dict[str, str] = field(default_factory=dict)
    args: dict[str, Any] = field(default_factory=dict)
    rows_path: str = ""
    symbol_field: str | None = None
    columns: dict[str, str] = field(default_factory=dict)


def load_mcp_specs(path: Path) -> list[MCPSourceSpec]:
    if not path.exists():
        return []
    data = tomllib.loads(path.read_text())
    specs = []
    for s in data.get("source", []):
        if not (s.get("url") or s.get("command")):
            raise ValueError(f"MCP source {s.get('name')!r} needs a url or a command")
        specs.append(
            MCPSourceSpec(
                name=s["name"],
                kind=DataKind(s["kind"]),
                tool=s["tool"],
                url=s.get("url"),
                command=s.get("command"),
                headers=s.get("headers", {}),
                env=s.get("env", {}),
                args=s.get("args", {}),
                rows_path=s.get("rows_path", ""),
                symbol_field=s.get("symbol_field"),
                columns=s.get("columns", {}),
            )
        )
    return specs


def render_args(args: Any, symbol: str) -> Any:
    if isinstance(args, str):
        return args.replace("{symbol}", symbol)
    if isinstance(args, dict):
        return {k: render_args(v, symbol) for k, v in args.items()}
    if isinstance(args, list):
        return [render_args(v, symbol) for v in args]
    return args


def dig(payload: Any, path: str) -> Any:
    for part in [p for p in path.split(".") if p]:
        payload = payload[int(part)] if isinstance(payload, list) else payload[part]
    return payload


def tool_result_json(result: Any) -> Any:
    """Prefer structured content; otherwise parse the first text block as JSON."""
    structured = getattr(result, "structuredContent", None)
    if structured:
        return structured
    for block in getattr(result, "content", []) or []:
        text = getattr(block, "text", None)
        if text:
            return json.loads(text)
    raise ValueError("MCP tool returned no JSON content")


class MCPToolSource(Source):
    """One MCP tool exposed as one kind of Mosaic data."""

    name = "mcp"
    provides = frozenset()

    def __init__(self, settings, http, spec: MCPSourceSpec, call_tool: ToolCaller | None = None):
        super().__init__(settings, http)
        self.spec = spec
        self.name = spec.name
        self.provides = frozenset({spec.kind})
        self._call_tool = call_tool or self._call_over_mcp

    async def _call_over_mcp(self, tool: str, args: dict) -> Any:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        from mcp.client.streamable_http import streamablehttp_client

        async with AsyncExitStack() as stack:
            if self.spec.url:
                read, write, _ = await stack.enter_async_context(
                    streamablehttp_client(self.spec.url, headers=self.spec.headers or None)
                )
            else:
                cmd = self.spec.command or []
                params = StdioServerParameters(command=cmd[0], args=cmd[1:], env=self.spec.env or None)
                read, write = await stack.enter_async_context(stdio_client(params))
            session = await stack.enter_async_context(ClientSession(read, write))
            await session.initialize()
            result = await session.call_tool(tool, args)
            if getattr(result, "isError", False):
                raise RuntimeError(f"MCP tool {tool} returned an error")
            return tool_result_json(result)

    async def fetch(self, kind: DataKind, symbol: str, **params) -> pd.DataFrame:
        payload = await self._call_tool(self.spec.tool, render_args(self.spec.args, symbol))
        rows = dig(payload, self.spec.rows_path)
        if isinstance(rows, dict):
            rows = [rows]
        df = pd.DataFrame(rows).rename(columns=self.spec.columns)
        if self.spec.symbol_field:
            col = self.spec.columns.get(self.spec.symbol_field, self.spec.symbol_field)
            if col in df.columns:
                df = df[df[col].astype(str).str.upper() == symbol.upper()].reset_index(drop=True)
        return df
