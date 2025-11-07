from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from api.v1.auth_routes import app as auth_router
from api.v1.telegram_routes import app as telegram_router
# --- Alkalmazás inicializálása ---
app = FastAPI(
    title="Worf API",
    description="FastAPI alap backend a Worf projekthez",
    version="1.0.0"
)

# --- CORS engedélyezés (frontend eléréshez pl. localhost:3000) ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(telegram_router)
