"""插件统一接口。

每个插件 = 一个 .py 文件 = 一个继承 BasePlugin 的类。
平台启动时自动扫描 app.plugins 目录、注册到 PLUGIN_REGISTRY。
"""
from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Any
import numpy as np


class Alert(dict):
    """统一的报警结构（dict 子类，便于 JSON 序列化）"""
    def __init__(self, obj_type: str, conf: float = 1.0,
                 level: str = "warn", message: str = "",
                 bbox: list | None = None, extra: dict | None = None):
        super().__init__(
            obj_type=obj_type, conf=float(conf), level=level,
            message=message, bbox=bbox or [], extra=extra or {},
        )


class BasePlugin(ABC):
    """所有业务插件的基类。

    生命周期：
        __init__(config, ctx)   平台创建实例
        on_start()              首帧前调用
        process(frame, results) 每一帧调用一次，返回 (annotated_frame, alerts[])
        on_stop()               停止时调用
    """
    # 子类必须重写这 3 项
    name: str = "base"
    description: str = ""
    config_schema: dict[str, Any] = {}      # 给前端动态生成表单的 JSON Schema 子集

    # 模型必须开启的能力（决定平台调用 model.track 还是 model.predict）
    requires_tracking: bool = False         # True → 平台用 model.track 并把 results 喂入

    def __init__(self, config: dict, ctx: dict):
        """
        ctx 里平台会注入：
          - camera_id: int
          - camera_name: str
          - frame_w, frame_h: int
          - emit_alert(alert: Alert, screenshot_bgr: np.ndarray) -> None
          - logger
        """
        self.config = config or {}
        self.ctx = ctx

    def on_start(self): pass
    def on_stop(self): pass

    @abstractmethod
    def process(self, frame: np.ndarray, results: Any) -> np.ndarray:
        """处理一帧，必须返回带标注的帧。
        报警通过 ctx['emit_alert'] 上报，不要靠返回值。
        """
        ...

