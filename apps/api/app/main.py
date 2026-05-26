"""
FastAPI 主应用入口。

定义 API 路由、CORS 中间件和 MCP Server 挂载。
MCP sub-app 的 lifespan 通过 FastAPI 的 lifespan 参数合并。
"""

import logging
from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send

from app.api.evals import router as evals_router
from app.api.memory import router as memory_router
from app.api.runs import router as runs_router
from app.api.sandbox import router as sandbox_router
from app.api.tools import router as tools_router
from app.core.config import settings

logger = logging.getLogger(__name__)

# 在模块级创建 MCP app（在 FastAPI 构造前），
# 以便将 lifespan 传给 FastAPI。
_mcp_app = None
_mcp_lifespan = None

if settings.mcp_server_enabled:
    try:
        from app.mcp.server import get_mcp_app

        _mcp_app = get_mcp_app()
        _mcp_lifespan = _mcp_app.lifespan
        logger.info(
            "MCP Server 准备挂载到 %s（bind_host=%s）",
            settings.mcp_server_path,
            settings.mcp_bind_host,
        )
    except Exception:
        logger.warning("MCP Server 初始化失败", exc_info=True)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    """
    FastAPI 应用 lifespan，合并 MCP sub-app 的 lifespan。

    FastMCP 的 StreamableHTTPSessionManager 需要在 lifespan 中
    初始化 task group，否则请求会报 RuntimeError。
    通过合并 lifespan 确保 MCP 的 startup/shutdown 正确执行。
    """
    if _mcp_lifespan:
        async with _mcp_lifespan(_mcp_app):
            yield
    else:
        yield


app = FastAPI(
    title="Agent Team Harness API",
    description="Multi-Agent Orchestration Runtime",
    version="0.1.0",
    lifespan=lifespan,
)

# OpenTelemetry 自动 instrumentation
if settings.otel_enabled:
    try:
        from app.core.otel import setup_otel, instrument_app

        setup_otel()
        instrument_app(app)
    except Exception:
        logger.warning("OpenTelemetry 初始化失败", exc_info=True)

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
app.include_router(memory_router, prefix="/api")


@app.get("/health")
async def health_check():
    return {"status": "ok"}


@app.get("/")
async def root():
    return {"message": "Agent Team Harness API", "docs": "/docs"}


# MCP Server 挂载
# 条件：mcp_server_enabled=True 且 MCP app 初始化成功时挂载
if _mcp_app is not None:
    if settings.mcp_api_key:
        # MCP API Key 校验中间件
        _api_key = settings.mcp_api_key

        class McpApiKeyMiddleware:
            """
            MCP API Key 校验中间件。

            拦截所有 /mcp 路径的请求，校验 X-MCP-API-Key header。
            当配置了 mcp_api_key 时，未携带正确 key 的请求返回 401。
            """

            def __init__(self, app: ASGIApp) -> None:
                self.app = app

            async def __call__(
                self, scope: Scope, receive: Receive, send: Send
            ) -> None:
                if scope["type"] == "http":
                    headers = dict(scope.get("headers", []))
                    api_key = headers.get(b"x-mcp-api-key", b"").decode()
                    if api_key != _api_key:
                        response = Response(
                            content='{"error": "Invalid or missing API key"}',
                            status_code=401,
                            media_type="application/json",
                        )
                        await response(scope, receive, send)
                        return
                await self.app(scope, receive, send)

        app.mount(settings.mcp_server_path, McpApiKeyMiddleware(_mcp_app))
    else:
        app.mount(settings.mcp_server_path, _mcp_app)
