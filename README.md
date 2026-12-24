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

## Deploy (Render)

`render.yaml` is a Render Blueprint. In the Render dashboard: **New → Blueprint**, pick this repo, then enter
`DATABASE_URL`, `PUBLIC_BASE_URL` and `OPENROUTER_API_KEY` when prompted. Seed the database once from any
machine with the same `DATABASE_URL`: `uv run python -m scripts.seed`.

Check it:

```bash
curl https://<service>.onrender.com/health
TOKEN=$(curl -s -X POST https://<service>.onrender.com/api/eval/token -H 'content-type: application/json' \
  -d '{"diet":"veg","allergens":[],"city":"Bengaluru","budget":500}' | jq -r .token)
curl -s -X POST https://<service>.onrender.com/mcp -H "authorization: Bearer $TOKEN" \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | jq '.result.tools[].name'
```
