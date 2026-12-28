import os
from pathlib import Path
from functools import lru_cache
from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from .policy import Transaction
from .store import Store, Conflict
from .sample import generate

app = FastAPI(title="Verdict", version="1.0")


@lru_cache
def store():
    return Store(cache_url=os.getenv("REDIS_URL"))


class Draft(BaseModel):
    source: str = Field(max_length=4096)


class Release(Draft):
    base: int = Field(ge=1)


@app.exception_handler(Conflict)
async def conflict(_, exc):
    return JSONResponse({"detail": str(exc)}, status_code=409)


@app.exception_handler(ValueError)
async def invalid(_, exc):
    return JSONResponse({"detail": str(exc)}, status_code=422)


@app.post("/api/decisions")
def decide(tx: Transaction):
    return store().decide(tx)


@app.get("/api/decisions")
def list_decisions(limit: int = Query(200, ge=1, le=1000)):
    return store().recent(limit)


@app.post("/api/simulate")
def simulate(n: int = Query(50, ge=1, le=500)):
    for tx in generate(n):
        store().decide(tx)
    return {"submitted": n}


@app.get("/api/policies")
def versions():
    return store().policies()


@app.post("/api/policies")
def publish(p: Release):
    return store().publish(p.source, p.base)


@app.post("/api/replay")
def replay(d: Draft, limit: int = Query(1000, ge=1, le=10000)):
    return store().replay(d.source, limit)


@app.get("/api/stats")
def stats():
    return store().stats()


@app.get("/metrics", response_class=PlainTextResponse)
def metrics():
    return "".join(
        f'verdict_decisions_total{{outcome="{k}"}} {v}\n' for k, v in stats().items()
    )


web = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if web.exists():
    app.mount("/", StaticFiles(directory=web, html=True))
