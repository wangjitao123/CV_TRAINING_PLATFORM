"""模型分发：把训练好的模型推到下游推理平台。

两种模式：
- url  : 把权重 7 天预签名 URL 给下游，下游自己来拉（推荐，省带宽）
- file : 直接 multipart POST 整个权重文件
"""
import io
import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.storage import storage
from app.models import DistributionTarget, Distribution, ModelEntry, Event
from app.schemas import TargetIn, TargetOut, DistributionOut, Resp

router = APIRouter(prefix="/api/distribution", tags=["distribution"])


# ============= 下发目标 CRUD =============
@router.get("/targets", response_model=Resp)
def list_targets(db: Session = Depends(get_db)):
    rows = db.query(DistributionTarget).order_by(DistributionTarget.id.desc()).all()
    return Resp(data=[TargetOut.model_validate(r) for r in rows])


@router.post("/targets", response_model=Resp)
def create_target(body: TargetIn, db: Session = Depends(get_db)):
    if db.query(DistributionTarget).filter_by(name=body.name).first():
        raise HTTPException(400, "name 已存在")
    t = DistributionTarget(**body.model_dump())
    db.add(t); db.commit(); db.refresh(t)
    return Resp(data=TargetOut.model_validate(t))


@router.put("/targets/{tid}", response_model=Resp)
def update_target(tid: int, body: TargetIn, db: Session = Depends(get_db)):
    t = db.get(DistributionTarget, tid)
    if not t: raise HTTPException(404)
    for k, v in body.model_dump().items(): setattr(t, k, v)
    db.commit(); db.refresh(t)
    return Resp(data=TargetOut.model_validate(t))


@router.delete("/targets/{tid}", response_model=Resp)
def delete_target(tid: int, db: Session = Depends(get_db)):
    t = db.get(DistributionTarget, tid)
    if not t: raise HTTPException(404)
    db.delete(t); db.commit()
    return Resp(msg="deleted")


@router.post("/targets/{tid}/test", response_model=Resp)
def test_target(tid: int, db: Session = Depends(get_db)):
    """连通性测试：GET base_url 看是否可达"""
    t = db.get(DistributionTarget, tid)
    if not t: raise HTTPException(404)
    try:
        with httpx.Client(timeout=8.0, verify=False) as c:
            r = c.get(t.base_url, headers=_build_headers(t))
        return Resp(data={"http": r.status_code, "ok": r.status_code < 500})
    except Exception as e:
        return Resp(code=500, msg=str(e))


# ============= 推送 =============
@router.post("/push", response_model=Resp)
def push(model_id: int, target_id: int, db: Session = Depends(get_db)):
    model = db.get(ModelEntry, model_id)
    target = db.get(DistributionTarget, target_id)
    if not model: raise HTTPException(404, "model not found")
    if not target: raise HTTPException(404, "target not found")
    if not target.enabled: raise HTTPException(400, "target 已禁用")
    if not model.weight_oss_key:
        raise HTTPException(400, "model 没有可用权重文件")

    rec = Distribution(model_id=model_id, target_id=target_id, status="pending")
    db.add(rec); db.commit(); db.refresh(rec)

    url = target.base_url.rstrip("/") + target.push_path
    headers = _build_headers(target)

    payload = {
        "model_id": model.id,
        "name": model.name,
        "version": model.version,
        "framework": model.framework,
        "arch": model.arch,
        "task_type": model.task_type,
        "metrics": model.metrics or {},
    }

    try:
        with httpx.Client(timeout=120.0, verify=False) as c:
            if target.push_mode == "url":
                # 给一个 7 天有效期的下载链接
                payload["weight_url"] = storage.presigned_get(
                    model.weight_oss_key, expires_seconds=7 * 86400
                )
                payload["weight_oss_key"] = model.weight_oss_key
                r = c.post(url, json=payload, headers=headers)
            else:
                # 直接传文件
                weight_bytes = storage.get_bytes(model.weight_oss_key)
                files = {
                    "file": (f"{model.name}_{model.version}.pt",
                             io.BytesIO(weight_bytes), "application/octet-stream")
                }
                r = c.post(url, data=payload, files=files, headers=headers)

        rec.http_status = r.status_code
        rec.request_payload = payload
        rec.response_text = (r.text or "")[:5000]
        rec.status = "success" if r.status_code < 300 else "failed"
        if rec.status == "failed":
            rec.error_msg = f"HTTP {r.status_code}"

    except Exception as e:
        rec.status = "failed"
        rec.error_msg = str(e)[:1000]

    if rec.status == "success":
        # 标记模型已发布
        if model.status == "draft":
            model.status = "published"

    db.add(Event(type="model.distributed",
                 ref_id=model.id,
                 payload={"target": target.name, "status": rec.status}))
    db.commit(); db.refresh(rec)
    return Resp(data=DistributionOut.model_validate(rec))


@router.get("/history", response_model=Resp)
def history(model_id: int | None = None, target_id: int | None = None,
            limit: int = 50, db: Session = Depends(get_db)):
    q = db.query(Distribution)
    if model_id: q = q.filter(Distribution.model_id == model_id)
    if target_id: q = q.filter(Distribution.target_id == target_id)
    rows = q.order_by(Distribution.id.desc()).limit(limit).all()
    return Resp(data=[DistributionOut.model_validate(r) for r in rows])


# ============= helper =============
def _build_headers(t: DistributionTarget) -> dict:
    h = dict(t.extra_headers or {})
    if t.auth_type == "bearer" and t.auth_value:
        h["Authorization"] = f"Bearer {t.auth_value}"
    elif t.auth_type == "api_key" and t.auth_value:
        h["X-API-Key"] = t.auth_value
    elif t.auth_type == "basic" and t.auth_value:
        import base64
        h["Authorization"] = "Basic " + base64.b64encode(t.auth_value.encode()).decode()
    return h

