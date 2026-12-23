# Twiggy Genie

Order food from any MCP-capable AI assistant. Three pieces:

- **Twiggy Commerce API**: restaurants, menus, carts, orders, order-status simulator (FastAPI + Postgres).
- **Twiggy MCP server**: remote Streamable HTTP at `/mcp`, per-user bearer auth.
- **Genie**: Twiggy's own web agent using the same MCP tools.

Work in progress.

## Local setup

```bash
uv sync
cp .env.example .env   # fill in DATABASE_URL and OPENROUTER_API_KEY
uv run uvicorn app.main:app --reload
curl localhost:8000/health
```
