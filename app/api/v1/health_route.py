from fastapi import APIRouter

app = APIRouter(prefix="/v1/health", tags=["Health"])


@app.get("/live")
async def live() -> dict[str, str]:
    """Liveness probe: nem érint DB-t/Redis-t, csak azt jelzi, hogy a folyamat él."""
    return {"status": "ok"}
