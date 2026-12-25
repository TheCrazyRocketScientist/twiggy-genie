import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def _db_url() -> str:
    url = os.environ["DATABASE_URL"]
    # SQLAlchemy needs the driver named explicitly to use psycopg 3.
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    # Fail fast on unreachable addresses instead of hanging (see README: IPv6 note).
    if "connect_timeout" not in url:
        url += ("&" if "?" in url else "?") + "connect_timeout=5"
    return url


DATABASE_URL = _db_url()
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")
# Seconds per order stage in the status simulator (PLACED -> ... -> DELIVERED).
ORDER_STAGE_SECONDS = int(os.environ.get("ORDER_STAGE_SECONDS", "45"))
# Public URL of this deployment (used as the issuer in MCP auth metadata).
PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "http://localhost:8000")
# Genie's model on OpenRouter (dated id so behaviour doesn't change underneath us) and the MCP endpoint it calls.
GENIE_MODEL = os.environ.get("GENIE_MODEL", "deepseek/deepseek-v4.1-flash-1214")
MCP_URL = os.environ.get("MCP_URL", f"http://127.0.0.1:{os.environ.get('PORT', '8000')}/mcp")
# Denial-of-wallet limits for /api/chat (the only endpoint that spends model money). In memory: a restart resets them.
CHAT_TURNS_PER_MINUTE = int(os.environ.get("CHAT_TURNS_PER_MINUTE", "10"))
CHAT_DAILY_BUDGET_USD = float(os.environ.get("CHAT_DAILY_BUDGET_USD", "1.5"))
# Per-user limits do not bound spend (POST /api/eval/token makes new users freely), so voice has a global cap too.
VOICE_DAILY_CALLS = int(os.environ.get("VOICE_DAILY_CALLS", "1000"))
SARVAM_API_KEY = os.environ.get("SARVAM_API_KEY", "").strip()  # optional: voice falls back to the browser's speech APIs
