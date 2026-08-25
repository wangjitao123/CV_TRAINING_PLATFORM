"""列举平台已注册的插件 + 配置 schema（供前端动态生成表单）"""
from fastapi import APIRouter, HTTPException
from app.plugins import list_plugins, get_plugin
from app.schemas import Resp

router = APIRouter(prefix="/api/plugins", tags=["plugins"])


@router.get("", response_model=Resp)
def list_all():
    return Resp(data=list_plugins())


@router.get("/{name}", response_model=Resp)
def get_one(name: str):
    cls = get_plugin(name)
    if not cls: raise HTTPException(404, f"plugin {name} not found")
    return Resp(data={
        "name": cls.name,
        "description": cls.description,
        "requires_tracking": cls.requires_tracking,
        "config_schema": cls.config_schema,
    })

