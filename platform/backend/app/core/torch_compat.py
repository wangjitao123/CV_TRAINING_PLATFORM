"""PyTorch 2.6 兼容补丁。

PyTorch 2.6 起 `torch.load` 默认 `weights_only=True`，会拒绝 ultralytics 的
pickle 全局（DetectionModel 等），导致 `YOLO("xxx.pt")` 报：
    WeightsUnpickler error: Unsupported global: GLOBAL ultralytics.nn.tasks.DetectionModel ...

调用 `patch_torch_load_for_ultralytics()` 即可：
  1) 把 ultralytics 常见模型类加进 add_safe_globals 白名单
  2) 兜底把 torch.load 的默认 weights_only 改回 False

幂等，多次调用安全。
"""
from __future__ import annotations

_PATCHED = False


def patch_torch_load_for_ultralytics() -> None:
    global _PATCHED
    if _PATCHED:
        return
    try:
        import torch
    except Exception:
        return

    # 白名单
    try:
        from ultralytics.nn.tasks import (
            DetectionModel, SegmentationModel, PoseModel, ClassificationModel,
        )
        torch.serialization.add_safe_globals([
            DetectionModel, SegmentationModel, PoseModel, ClassificationModel,
        ])
    except Exception:
        pass

    # 兜底：把默认 weights_only 改回 False
    _orig = torch.load

    def _torch_load_compat(*args, **kwargs):
        kwargs.setdefault("weights_only", False)
        return _orig(*args, **kwargs)

    torch.load = _torch_load_compat
    _PATCHED = True

