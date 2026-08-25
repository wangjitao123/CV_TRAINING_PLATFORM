"""插件自动发现 + 注册器。

约定：app/plugins/*.py 里凡是 BasePlugin 的子类（且非 base 本身）都会自动注册。
通过 .name 作为唯一 key。
"""
import importlib
import pkgutil
from typing import Type

from app.plugins.base import BasePlugin, Alert  # noqa

PLUGIN_REGISTRY: dict[str, Type[BasePlugin]] = {}


def _discover():
    import app.plugins as pkg
    for _, mod_name, _ in pkgutil.iter_modules(pkg.__path__):
        if mod_name in ("base", "__init__"):
            continue
        mod = importlib.import_module(f"app.plugins.{mod_name}")
        for attr in dir(mod):
            obj = getattr(mod, attr)
            if isinstance(obj, type) and issubclass(obj, BasePlugin) and obj is not BasePlugin:
                PLUGIN_REGISTRY[obj.name] = obj
    print(f"✅ 发现插件 {len(PLUGIN_REGISTRY)} 个：{list(PLUGIN_REGISTRY.keys())}")


def get_plugin(name: str) -> Type[BasePlugin] | None:
    return PLUGIN_REGISTRY.get(name)


def list_plugins() -> list[dict]:
    return [
        {
            "name": cls.name,
            "description": cls.description,
            "requires_tracking": cls.requires_tracking,
            "config_schema": cls.config_schema,
        }
        for cls in PLUGIN_REGISTRY.values()
    ]


# 模块导入即触发发现
_discover()

