from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes.allen import router as allen_router
from api.routes.pyq_pg import router as pyq_pg_router
from api.routes.fsrs import allen_router as allen_fsrs_router, pyq_pg_router as pyq_pg_fsrs_router
from api.routes.settings import router as settings_router
from api.routes.dbviz import router as dbviz_router
from api.routes.legacy_json import router as legacy_router

app = FastAPI(title="JEE PYQ API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(allen_router)
app.include_router(allen_fsrs_router)
app.include_router(pyq_pg_router)
app.include_router(pyq_pg_fsrs_router)
app.include_router(settings_router)
app.include_router(dbviz_router)
app.include_router(legacy_router)
