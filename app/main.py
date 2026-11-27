from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api import chat, knowledge, system, tickets
from app.config import settings
from app.core.rag import ingest_docs_dir, list_documents
from app.db.database import init_db
from app.demo_seed import seed_demo_data
from app.utils import logger

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.ensure_dirs()
    init_db()
    if settings.auto_ingest:
        try:
            if not list_documents():
                results = ingest_docs_dir(force=False)
                logger.info("首次启动完成内置知识库索引：%s 篇文档", len(results))
        except Exception as exc:  # noqa: BLE001
            logger.warning("启动索引失败，可在知识库页面手动重建：%s", exc)
    if settings.seed_demo:
        try:
            created = seed_demo_data()
            if created:
                logger.info("已初始化 %s 张演示工单", created)
        except Exception as exc:  # noqa: BLE001
            logger.warning("演示数据初始化失败: %s", exc)
    logger.info("%s 启动完成，访问 http://localhost:%s", settings.app_name, settings.port)
    yield


app = FastAPI(
    title=settings.app_name,
    version=__version__,
    description=(
        "面向企业制度查询与工单处理的可演示 Agent：RAG 引用溯源、LangGraph 状态机、"
        "Function Calling 工具、人工确认与工单审批。"
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat.router, prefix="/api")
app.include_router(knowledge.router, prefix="/api")
app.include_router(tickets.router, prefix="/api")
app.include_router(system.router, prefix="/api")


@app.exception_handler(ValueError)
async def handle_value_error(_, exc: ValueError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.get("/api")
def api_index():
    return {
        "app": settings.app_name,
        "version": __version__,
        "docs": "/docs",
        "health": "/api/health",
    }


STATIC_DIR = Path(__file__).parent / "static"
if STATIC_DIR.exists():
    app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="web")
