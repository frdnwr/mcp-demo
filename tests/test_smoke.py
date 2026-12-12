#!/usr/bin/env python3
"""End-to-end smoke test: start the server over stdio and drive it like a real client."""
import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent
PY = str(ROOT / ".venv" / "bin" / "python")


def text_of(result) -> str:
    parts = []
    for item in result.content:
        if getattr(item, "type", None) == "text":
            parts.append(item.text)
    return "\n".join(parts)


async def main() -> int:
    params = StdioServerParameters(command=PY, args=[str(ROOT / "server.py")],
                                   env={"MCP_TRANSPORT": "stdio"})
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = (await session.list_tools()).tools
            names = sorted(t.name for t in tools)
            print("tools:", names)
            assert {"search_articles", "get_article", "open_ticket", "list_open_tickets"} <= set(names)

            res = await session.call_tool("search_articles", {"query": "why am I charged VAT", "limit": 2})
            payload = json.loads(text_of(res))
            print("search hit:", payload["results"][0]["id"], "|", payload["results"][0]["title"])
            assert payload["results"][0]["id"] == "billing-vat"

            res = await session.call_tool("get_article", {"article_id": "api-rate-limits"})
            print("article:", json.loads(text_of(res))["title"])

            res = await session.call_tool("open_ticket", {
                "subject": "Smoke test ticket",
                "body": "Created by tests/test_smoke.py",
                "customer_email": "qa@example.com",
                "priority": "low",
            })
            ticket = json.loads(text_of(res))
            print("ticket:", ticket["ticket_id"])

            res = await session.call_tool("list_open_tickets", {"limit": 5})
            listed = json.loads(text_of(res))
            print("open tickets:", listed["count"])

            resources = (await session.list_resources()).resources
            print("resources:", [str(r.uri) for r in resources])

            bad = await session.call_tool("get_article", {"article_id": "nope"})
            assert "error" in json.loads(text_of(bad))
            print("error path: ok")
    print("\nALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
