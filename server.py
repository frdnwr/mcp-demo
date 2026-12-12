"""Support Desk MCP — a small, real MCP server that gives an AI assistant access to
a company's help centre and ticket queue.

Transport: stdio (default, for Claude Desktop / Cursor) or streamable-http (for hosted use).
Auth: set DEMO_API_TOKEN to require a bearer token on HTTP transport.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import uuid
from pathlib import Path
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from pydantic import Field

ROOT = Path(__file__).resolve().parent
ARTICLES = json.loads((ROOT / "data" / "articles.json").read_text(encoding="utf-8"))
TICKETS_PATH = ROOT / "data" / "tickets.json"
API_TOKEN = os.environ.get("DEMO_API_TOKEN", "")

mcp = MCPServer(
    name="support-desk",
    title="Support Desk",
    version="1.0.0",
    instructions=(
        "Use this server to answer customer questions from the help centre and to file support "
        "tickets. Always search the help centre before opening a ticket. Quote article ids in your "
        "answers so the customer can read the source."
    ),
)


# ── storage (JSON file so the demo survives a restart) ────────────────────────
def _load_tickets() -> list[dict]:
    if TICKETS_PATH.exists():
        return json.loads(TICKETS_PATH.read_text(encoding="utf-8"))
    return []


def _save_tickets(tickets: list[dict]) -> None:
    TICKETS_PATH.parent.mkdir(parents=True, exist_ok=True)
    TICKETS_PATH.write_text(json.dumps(tickets, indent=2, ensure_ascii=False), encoding="utf-8")


def _score(article: dict, terms: list[str]) -> int:
    haystack = " ".join([article["title"], article["body"], " ".join(article.get("tags", []))]).lower()
    return sum(haystack.count(t) for t in terms)


# ── tools ────────────────────────────────────────────────────────────────────
@mcp.tool(description="Search the help centre. Returns the best matching articles with a snippet.")
def search_articles(
    query: Annotated[str, Field(description="What the customer is asking about, in their words")],
    limit: Annotated[int, Field(ge=1, le=10, description="How many articles to return")] = 3,
) -> dict:
    terms = [t for t in re.findall(r"\w+", query.lower()) if len(t) > 2]
    if not terms:
        return {"query": query, "results": [], "note": "empty query"}
    ranked = sorted(
        ({**a, "_score": _score(a, terms)} for a in ARTICLES),
        key=lambda a: a["_score"],
        reverse=True,
    )
    hits = [a for a in ranked if a["_score"] > 0][:limit]
    return {
        "query": query,
        "count": len(hits),
        "results": [
            {
                "id": a["id"],
                "title": a["title"],
                "snippet": a["body"][:240].strip() + ("…" if len(a["body"]) > 240 else ""),
                "url": a.get("url", f"https://example.com/help/{a['id']}"),
                "score": a["_score"],
            }
            for a in hits
        ],
        "note": None if hits else "no article matched — consider opening a ticket",
    }


@mcp.tool(description="Read one help-centre article in full.")
def get_article(
    article_id: Annotated[str, Field(description="Article id from search_articles, e.g. 'billing-vat'")]
) -> dict:
    for a in ARTICLES:
        if a["id"] == article_id:
            return a
    return {"error": f"no article with id {article_id!r}", "available_ids": [a["id"] for a in ARTICLES]}


@mcp.tool(description="Open a support ticket. Returns the ticket id the customer can be given.")
def open_ticket(
    subject: Annotated[str, Field(min_length=3, max_length=120)],
    body: Annotated[str, Field(description="What the customer said, plus what was already tried")],
    customer_email: Annotated[str, Field(description="Where the reply should go")],
    priority: Annotated[Literal["low", "normal", "high"], Field(description="Urgency")] = "normal",
) -> dict:
    tickets = _load_tickets()
    ticket = {
        "id": f"TCK-{uuid.uuid4().hex[:6].upper()}",
        "subject": subject.strip(),
        "body": body.strip(),
        "customer_email": customer_email.strip(),
        "priority": priority,
        "status": "open",
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    tickets.append(ticket)
    _save_tickets(tickets)
    return {"ticket_id": ticket["id"], "status": "open", "priority": priority,
            "message": f"Ticket {ticket['id']} created. The support team replies within one business day."}


@mcp.tool(description="List open tickets, newest first. Useful for 'what is waiting on us?'.")
def list_open_tickets(limit: Annotated[int, Field(ge=1, le=50)] = 10) -> dict:
    tickets = [t for t in _load_tickets() if t.get("status") == "open"]
    tickets.sort(key=lambda t: t["created_at"], reverse=True)
    return {"count": len(tickets), "tickets": tickets[:limit]}


# ── resources and prompts ────────────────────────────────────────────────────
@mcp.resource("docs://handbook", description="Support handbook: tone, escalation rules, refunds")
def handbook() -> str:
    return (
        "# Support handbook\n"
        "- Answer from the help centre first; never invent policy.\n"
        "- Quote the article id you used.\n"
        "- Refunds above $200 need a human: open a ticket with priority=high.\n"
        "- Tone: short, direct, no exclamation marks, no emoji.\n"
        "- If the help centre has no answer, say so and open a ticket.\n"
    )


@mcp.prompt(title="Draft a customer reply")
def draft_reply(customer_message: str, ticket_id: str = "") -> str:
    return (
        "Draft a reply to this customer using only the help centre.\n"
        f"Customer message: {customer_message}\n"
        f"Ticket: {ticket_id or 'none'}\n"
        "Search first, cite the article id, keep it under 120 words."
    )


# ── transport ────────────────────────────────────────────────────────────────
def bearer_auth(asgi_app):
    """Minimal bearer-token check in front of the streamable-http app."""
    async def wrapped(scope, receive, send):
        if scope["type"] == "http" and API_TOKEN:
            headers = dict(scope.get("headers") or [])
            auth = headers.get(b"authorization", b"").decode()
            if auth != f"Bearer {API_TOKEN}":
                await send({"type": "http.response.start", "status": 401,
                            "headers": [(b"content-type", b"application/json"),
                                        (b"www-authenticate", b'Bearer realm="support-desk"')]})
                await send({"type": "http.response.body",
                            "body": b'{"error":"unauthorized","hint":"send Authorization: Bearer <DEMO_API_TOKEN>"}'})
                return
        await asgi_app(scope, receive, send)
    return wrapped


def main() -> None:
    transport = os.environ.get("MCP_TRANSPORT", "stdio")
    if transport == "stdio":
        mcp.run()
    elif transport == "http":
        import uvicorn
        app = bearer_auth(mcp.streamable_http_app())
        uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8080")),
                    log_level=os.environ.get("LOG_LEVEL", "info"))
    else:
        sys.exit(f"unknown MCP_TRANSPORT={transport!r} (use stdio or http)")


if __name__ == "__main__":
    main()
