"""模型注册表 + 在线推断（占位，后续接业务插件）"""
import os
import tempfile
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.storage import storage
from app.models import ModelEntry
from app.schemas import Resp

router = APIRouter(prefix="/api/models", tags=["models"])


@router.get("", response_model=Resp)
def list_models(project_id: int | None = None, db: Session = Depends(get_db)):
    q = db.query(ModelEntry)
    if project_id:
        # 既保留本项目下训练产出的模型，也带上未绑定项目（project_id IS NULL）
        # 的"通用/导入模型"，这样 AI 预标弹窗才能选到手动导入的模型。
        q = q.filter(or_(ModelEntry.project_id == project_id,
                         ModelEntry.project_id.is_(None)))
    rows = q.order_by(ModelEntry.id.desc()).all()
    return Resp(data=[
        {"id": r.id, "name": r.name, "version": r.version,
         "arch": r.arch, "task_type": r.task_type, "status": r.status,
         "metrics": r.metrics, "created_at": r.created_at}
        for r in rows
    ])


@router.get("/{mid}/download_url", response_model=Resp)
def download_url(mid: int, db: Session = Depends(get_db)):
    m = db.get(ModelEntry, mid)
    if not m or not m.weight_oss_key:
        raise HTTPException(404)
    return Resp(data={"url": storage.presigned_get(m.weight_oss_key)})


@router.get("/{mid}/classes", response_model=Resp)
def model_classes(mid: int, db: Session = Depends(get_db)):
    """读取该模型权重的内置 names（用于前端 AI 预标的类别下拉框）。"""
    from app.core.torch_compat import patch_torch_load_for_ultralytics
    patch_torch_load_for_ultralytics()
    from ultralytics import YOLO

    m = db.get(ModelEntry, mid)
    if not m: raise HTTPException(404)
    if not m.weight_oss_key:
        return Resp(data={"classes": []})

    raw = storage.get_bytes(m.weight_oss_key)
    fd, tmp = tempfile.mkstemp(suffix=".pt"); os.close(fd)
    with open(tmp, "wb") as f: f.write(raw)
    try:
        names = YOLO(tmp).names or {}
        classes = [names[k] for k in sorted(names.keys())]
        return Resp(data={"classes": classes})
    finally:
        try: os.unlink(tmp)
        except: pass


@router.post("/import", response_model=Resp)
async def import_model(name: str, version: str = "v1",
                        arch: str = "yolov8n", task_type: str = "detection",
                        file: UploadFile = File(...),
                        db: Session = Depends(get_db)):
    raw = await file.read()
    key = f"models/imported/{name}_{version}.pt"
    storage.put_bytes(key, raw, "application/octet-stream")
    m = ModelEntry(name=name, version=version, arch=arch, task_type=task_type,
                    weight_oss_key=key, framework="ultralytics", status="published")
    db.add(m); db.commit(); db.refresh(m)
    return Resp(data={"id": m.id})


# ---- 同步推断（小图/视频，单条） ----
@router.post("/{mid}/predict", response_model=Resp)
async def predict(mid: int, file: UploadFile = File(...),
                   conf: float = 0.4, db: Session = Depends(get_db)):
    """按 model.task_type 返回不同结构的结果：
       detection      → {boxes:[{xyxy,cls,conf}]}
       segmentation   → {masks:[{cls,conf,polygon}]}
       classification → {top1:{name,prob}, probs:{...}}
       video_action   → 暂返回 {note:'此模型应在下游推理平台运行'}
    """
    from app.core.torch_compat import patch_torch_load_for_ultralytics
    patch_torch_load_for_ultralytics()
    from ultralytics import YOLO
    m = db.get(ModelEntry, mid)
    if not m: raise HTTPException(404)

    raw = await file.read()
    fd, tmp = tempfile.mkstemp(suffix="." + (file.filename or "x").split(".")[-1])
    os.close(fd)
    with open(tmp, "wb") as f: f.write(raw)

    weight_local = tmp + ".pt"
    with open(weight_local, "wb") as f:
        f.write(storage.get_bytes(m.weight_oss_key))

    try:
        if m.task_type == "video_action":
            return Resp(data={"note": "video_action 模型推断请在下游推理平台运行"})

        model = YOLO(weight_local)
        res = model.predict(tmp, conf=conf, verbose=False)
        r0 = res[0]

        # ---------- 分类 ----------
        if m.task_type == "classification":
            probs = r0.probs
            if probs is None:
                return Resp(data={"note": "no probs"})
            names = r0.names or {}
            arr = probs.data.cpu().numpy().tolist()
            top_idx = int(probs.top1)
            return Resp(data={
                "top1": {"name": names.get(top_idx, str(top_idx)),
                          "prob": float(probs.top1conf)},
                "probs": {names.get(i, str(i)): float(p) for i, p in enumerate(arr)},
            })

        # ---------- 分割 ----------
        if m.task_type == "segmentation":
            out = []
            masks = getattr(r0, "masks", None)
            if masks is not None and r0.boxes is not None:
                xy_list = masks.xy or []
                for i, b in enumerate(r0.boxes):
                    poly = xy_list[i].tolist() if i < len(xy_list) else []
                    out.append({
                        "cls": int(b.cls[0]),
                        "conf": float(b.conf[0]),
                        "polygon": poly,
                    })
            return Resp(data={"masks": out, "names": r0.names})

        # ---------- 检测（默认） ----------
        boxes = []
        if r0.boxes is not None:
            for b in r0.boxes:
                boxes.append({
                    "xyxy": b.xyxy.cpu().numpy().tolist()[0],
                    "cls": int(b.cls[0]),
                    "conf": float(b.conf[0]),
                })
        return Resp(data={"boxes": boxes, "names": r0.names})

    finally:
        for p in [tmp, weight_local]:
            try: os.unlink(p)
            except: pass

