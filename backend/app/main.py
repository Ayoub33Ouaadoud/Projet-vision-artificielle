"""FastAPI application entry point."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.config import (ANNOTATED_DIR, ANONYMIZED_DIR, FRONTEND_ORIGIN, MODEL_WEIGHTS,
                        REPORT_DIR, API_AUTH_MODE, API_KEY, UPLOAD_DIR)
from app.database import init_db
from app.services.inference import load_model
from app.services.auth import router as auth_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(application: FastAPI):
	if API_AUTH_MODE.lower() == "required" and not API_KEY:
		raise RuntimeError("API_AUTH_MODE=required mais API_KEY est absent")
	for directory in (UPLOAD_DIR, ANNOTATED_DIR, REPORT_DIR, ANONYMIZED_DIR):
		directory.mkdir(parents=True, exist_ok=True)
	init_db()
	model, model_status = load_model(MODEL_WEIGHTS)
	application.state.model = model
	application.state.model_status = model_status
	application.state.model_path = MODEL_WEIGHTS
	logging.getLogger("autoinspect").info("backend_ready model_status=%s", model_status)
	yield


app = FastAPI(
	title="AutoInspect AI API",
	description="API locale d’inspection visuelle automobile. Les résultats sont indicatifs et nécessitent une validation humaine.",
	version="0.1.0",
	lifespan=lifespan,
)
app.add_middleware(
	CORSMiddleware,
	allow_origins=list({FRONTEND_ORIGIN, "http://localhost:5173", "http://127.0.0.1:5173"}),
	allow_credentials=False,
	allow_methods=["GET", "POST", "PATCH"],
	allow_headers=["Content-Type", "Authorization"],
)
app.include_router(auth_router)
app.include_router(router)


@app.get("/")
def root() -> dict[str, str]:
	return {"name": "AutoInspect AI API", "docs": "/docs", "health": "/api/health"}
