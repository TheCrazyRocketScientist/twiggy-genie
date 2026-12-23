from fastapi import FastAPI
from sqlalchemy import text

from app.db import engine

app = FastAPI(title="Twiggy")


@app.get("/health")
def health():
    with engine.connect() as conn:
        conn.execute(text("select 1"))
    return {"status": "ok", "db": "ok"}
