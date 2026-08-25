"""CV 训练中台 - FastAPI 入口"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from app.core.config import settings
from app.core.db import init_db
from app.api import (
    projects, datasets, images, annotations,
    training, models_zoo, system,
    plugins as plugins_api, cameras,
    distribution, videos,
)

app = FastAPI(
    title=settings.platform_name,
    version="0.1.0",
    description="CV 训练中台 Phase 0：项目/数据集/标注/训练/模型/推断",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# 路由注册
app.include_router(projects.router)
app.include_router(datasets.router)
app.include_router(images.router)
app.include_router(annotations.router)
app.include_router(training.router)
app.include_router(models_zoo.router)
app.include_router(system.router)
app.include_router(plugins_api.router)
app.include_router(cameras.router)
app.include_router(distribution.router)
app.include_router(videos.router)


@app.on_event("startup")
def on_startup():
    init_db()
    print(f"🚀 {settings.platform_name} 已启动")
    print("📑 API 文档: http://localhost:8002/docs")
    print(f"🏷  Label Studio: {settings.ls_public_url}")
    print(f"📦 MinIO Console: {settings.minio_public_endpoint.replace(':9000', ':9001')}")


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def index():
    return f"""
    <html><head><title>{settings.platform_name}</title>
    <style>body{{font-family:sans-serif;max-width:800px;margin:40px auto;color:#333}}
    a{{color:#2563eb;text-decoration:none}}h1{{color:#0f172a}}
    .card{{background:#f8fafc;padding:14px 18px;border-radius:8px;margin:10px 0}}</style>
    </head><body>
    <h1>🤖 {settings.platform_name} <small>v0.1.0</small></h1>
    <div class="card">📑 <a href="/docs">Swagger API 文档</a></div>
    <div class="card">📊 <a href="/api/system/stats">平台统计</a></div>
    <div class="card">🏷 <a href="{settings.ls_public_url}" target="_blank">Label Studio</a></div>
    <div class="card">📦 <a href="{settings.minio_public_endpoint.replace(':9000', ':9001')}" target="_blank">MinIO Console</a></div>
    <p>Phase 0 已就绪。前端 Dashboard 在 Phase 4 实现，当前用 Swagger 调通主流程。</p>
    </body></html>
    """

