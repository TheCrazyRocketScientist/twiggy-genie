from fastapi import FastAPI
from sqlalchemy import text

from app.api_account import router as account_router
from app.db import engine

app = FastAPI(title="Twiggy")
app.include_router(account_router)


@app.get("/health")
def health():
    with engine.connect() as conn:
        conn.execute(text("select 1"))
    return {"status": "ok", "db": "ok"}
