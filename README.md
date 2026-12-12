# Support Desk MCP

A small, working [Model Context Protocol](https://modelcontextprotocol.io) server that gives an AI
assistant access to a company's help centre and support ticket queue. Built as a reference
implementation: 4 tools, 1 resource, 1 prompt, stdio **and** streamable-HTTP transports, bearer
authentication, and a smoke test that drives it exactly like a real client.

It is the shape most "connect Claude / ChatGPT to our data" projects actually need — and it runs in
under a second.

```
Claude Desktop / Cursor / any MCP client
        │  stdio  (local)          │  HTTPS + Bearer token (hosted)
        ▼                          ▼
   server.py  ──►  search_articles · get_article · open_ticket · list_open_tickets
                        │
                        ├── data/articles.json   (help centre corpus)
                        ├── data/tickets.json    (ticket store)
                        └── docs://handbook      (tone + escalation policy, as a resource)
```

## Tools exposed

| tool | what it does |
|---|---|
| `search_articles` | Keyword search over the help centre, returns matches with snippet, url and score |
| `get_article` | Full text of one article by id |
| `open_ticket` | Creates a ticket and returns the id to give the customer |
| `list_open_tickets` | Newest open tickets — "what is waiting on us?" |

Plus the resource `docs://handbook` (support policy) and the prompt `draft_reply` (answer from the
help centre, cite the article id, under 120 words).

## Quick start

```bash
git clone https://github.com/frdnwr/mcp-demo.git
cd mcp-demo
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

# 1. drive it manually over stdio
.venv/bin/python tests/test_smoke.py

# 2. or run it as a hosted HTTP server with a bearer token
MCP_TRANSPORT=http DEMO_API_TOKEN=secret PORT=8080 .venv/bin/python server.py

# 3. call it like a client would
curl -s -X POST http://127.0.0.1:8080/mcp \
  -H 'Authorization: Bearer secret' \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"curl","version":"1"}}}'
```

## Client configuration

**Claude Desktop** (`~/Library/Application Support/Claude/claude_desktop_config.json` on macOS,
`%APPDATA%\Claude\claude_desktop_config.json` on Windows):

```json
{
  "mcpServers": {
    "support-desk": {
      "command": "/absolute/path/to/mcp-demo/.venv/bin/python",
      "args": ["/absolute/path/to/mcp-demo/server.py"]
    }
  }
}
```

**Cursor / Claude Code / Hermes** and any client that speaks streamable HTTP:

```json
{
  "mcpServers": {
    "support-desk": {
      "url": "https://your-host.example.com/mcp",
      "headers": { "Authorization": "Bearer <DEMO_API_TOKEN>" }
    }
  }
}
```

## Why it is written this way

- **Tools return structured data, not prose.** `search_articles` returns ids, snippets and scores so
  the model can cite its source instead of paraphrasing from memory.
- **`instructions` on the server** tell the assistant the order of operations (search before opening
  a ticket, quote ids). Policy lives in the resource, not in the prompt of one client.
- **Auth is a real header check, not a TODO.** `DEMO_API_TOKEN` unset = open (local dev); set = every
  HTTP request needs `Authorization: Bearer …`, answered with `401` + `WWW-Authenticate` otherwise.
- **The test is a client.** `tests/test_smoke.py` spawns the server and speaks MCP to it, so it
  catches protocol breakage, not just Python errors.
- **Stateless ticket store on disk** so the demo survives restarts without a database.

## Deploy

```bash
docker build -t support-desk-mcp .
docker run -p 8080:8080 -e DEMO_API_TOKEN=secret support-desk-mcp
```

Works unchanged on Fly.io, Render, Railway or a plain VPS behind Caddy/nginx. For multi-tenant or
production use, swap `data/tickets.json` for Postgres and put the token check behind your identity
provider — the MCP layer does not change.

## Extending it

1. Add a function to `server.py` with `@mcp.tool()` and a typed signature (the schema is generated).
2. Add a test call in `tests/test_smoke.py`.
3. Restart the client — MCP clients pick up the new tool list on reconnect.

## License

MIT
