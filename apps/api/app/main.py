from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.evals import router as evals_router
from app.api.runs import router as runs_router
from app.api.sandbox import router as sandbox_router
from app.api.tools import router as tools_router
from app.core.config import settings

app = FastAPI(
    title="Agent Team Harness API",
    description="Multi-Agent Orchestration Runtime",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[f"http://localhost:{3000}"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(runs_router, prefix="/api")
app.include_router(evals_router, prefix="/api")
app.include_router(sandbox_router, prefix="/api")
app.include_router(tools_router, prefix="/api")


@app.get("/health")
async def health_check():
    return {"status": "ok"}


@app.get("/")
async def root():
    return {"message": "Agent Team Harness API", "docs": "/docs"}
