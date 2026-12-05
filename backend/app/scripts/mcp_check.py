"""Call an MCP server like an AI client would, and print what it offers (OPS-68).

    python -m app.scripts.mcp_check                         # OpsPilot's server on MCP_SERVER_PORT
    python -m app.scripts.mcp_check --url http://mcp:8001/mcp   # from another container
    python -m app.scripts.mcp_check --call search_incidents '{"limit": 3}'

Lists the tools (read-only ones marked), then optionally calls one and
prints its JSON result. Exits with 1 if the server can't be reached or the
call fails.

It calls **read-only tools only** (the server's `readOnlyHint`). A write tool
runs only for an approved pending action, in the app (OPS-72), never from here.
"""

import argparse
import json
import sys
from typing import Any  # a URL, or a server object in tests

import anyio
from mcp import Client

from app.core.config import get_settings


async def check(url: Any, tool: str | None, arguments: dict) -> int:
    async with Client(url) as client:
        info = client.server_info
        print(f"Connected to {info.name if info else '?'} {info.version if info else ''}".strip())
        read_only_tools = set()
        for item in (await client.list_tools()).tools:
            read_only = bool(item.annotations and item.annotations.read_only_hint)
            if read_only:
                read_only_tools.add(item.name)
            print(f"  {'read ' if read_only else 'WRITE'}  {item.name}")
        if tool is None:
            return 0
        if tool not in read_only_tools:
            print(
                f"Not calling {tool}: only read-only tools are called from here. "
                "Write tools run through an approved action in OpsPilot.",
                file=sys.stderr,
            )
            return 1
        result = await client.call_tool(tool, arguments)
        if result.is_error:
            print(f"{tool} failed: {result.content[0].text}", file=sys.stderr)
            return 1
        print(json.dumps(result.structured_content, indent=2, ensure_ascii=False))
        return 0


def main() -> None:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="List (and call) an MCP server's tools.")
    parser.add_argument(
        "--url",
        default=f"http://127.0.0.1:{settings.mcp_server_port}/mcp",
        help="the server's streamable HTTP URL (default: OpsPilot's on this machine)",
    )
    parser.add_argument("--call", metavar="TOOL", help="call this tool")
    parser.add_argument("arguments", nargs="?", default="{}", help="the tool's arguments (JSON)")
    args = parser.parse_args()
    try:
        code = anyio.run(check, args.url, args.call, json.loads(args.arguments))
    except Exception as error:  # noqa: BLE001  (a CLI: report, don't crash)
        print(f"Couldn't use {args.url}: {error}", file=sys.stderr)
        code = 1
    sys.exit(code)


if __name__ == "__main__":
    main()
