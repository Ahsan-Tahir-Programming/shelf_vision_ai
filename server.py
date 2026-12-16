# server.py
from contextlib import asynccontextmanager
import os
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.core.demo_seed import ensure_demo_data_seeded


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_demo_data_seeded()
    yield


app = FastAPI(
    title="ShelfVision AI API",
    description="Retail shelf compliance analysis powered by Gemini Vision + LangGraph",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api")

FRONTEND_BUILD = "frontend/dist"

if os.path.exists(FRONTEND_BUILD):
    assets_dir = os.path.join(FRONTEND_BUILD, "assets")
    if os.path.exists(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/")
    async def serve_react():
        return FileResponse(os.path.join(FRONTEND_BUILD, "index.html"))

    @app.get("/{full_path:path}")
    async def serve_react_routes(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        index = os.path.join(FRONTEND_BUILD, "index.html")
        if os.path.exists(index):
            return FileResponse(index)
        raise HTTPException(status_code=404, detail="Frontend build not found")
else:
    @app.get("/")
    async def root():
        return {
            "message": "ShelfVision AI API is running",
            "docs": "/docs",
            "health": "/api/health",
        }
