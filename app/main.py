from fastapi import FastAPI, HTTPException
from sqlalchemy import text

from .db import engine
from .routers import auth

app = FastAPI(title="Procurement & Purchase Requisitions")
app.include_router(auth.router)


@app.get("/health")
def health():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(status_code=503, detail={"status": "error", "db": "unreachable"})
    return {"status": "ok", "db": "ok"}