from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api_account import router as account_router
from app.api_chat import router as chat_router
from app.api_groups import router as groups_router
from app.api_voice import router as voice_router
from app.mcp_server import mcp, mcp_app


@asynccontextmanager
async def lifespan(_: FastAPI):
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Twiggy", lifespan=lifespan)
app.include_router(account_router)
app.include_router(chat_router)
app.include_router(groups_router)
app.include_router(voice_router)


@app.get("/health")
def health():
    # No database query: Render checks this every few seconds, which would keep Neon's compute from ever
    # scaling to zero and use up the free plan's monthly compute hours. The pool's pre-ping covers the database.
    return {"status": "ok"}


STATIC = Path(__file__).parent / "static"  # the React app, built from frontend/ (npm run build)


@app.get("/", include_in_schema=False)
def genie_ui():
    return FileResponse(STATIC / "index.html")


app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")  # hashed file names: cache-safe


# Serves POST /mcp. Mounted last at the root so the routes above take precedence.
app.mount("/", mcp_app)
