from fastapi import APIRouter
from pydantic import BaseModel

app = APIRouter(prefix="/mcp", tags=["MCP"])


class AddRequest(BaseModel):
    a: float
    b: float


class AddResponse(BaseModel):
    result: float


class HealthResponse(BaseModel):
    status: str


@app.get("/health", response_model=HealthResponse)
async def health_check():
    return HealthResponse(status="ok")


@app.post("/add", response_model=AddResponse)
async def add(req: AddRequest):
    return AddResponse(result=req.a + req.b)
