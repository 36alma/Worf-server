from fastapi import APIRouter, Request
app = APIRouter(
    prefix="/v1/settings/",
    tags=["Settings"]
)
