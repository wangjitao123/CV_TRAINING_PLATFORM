"""摄像头 CRUD + 启停 + MJPEG 流（从 Redis 拉最新帧）"""
import time
import redis
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.models import Camera
from app.schemas import CameraIn, CameraOut, Resp
from app.plugins import get_plugin

router = APIRouter(prefix="/api/cameras", tags=["cameras"])

_redis = redis.from_url(settings.redis_url)


def _to_out(c: Camera) -> CameraOut:
    o = CameraOut.model_validate(c)
    o.mjpeg_url = f"/api/cameras/{c.id}/mjpeg"
    return o


@router.get("", response_model=Resp)
def list_cams(project_id: int | None = None, db: Session = Depends(get_db)):
    q = db.query(Camera)
    if project_id: q = q.filter(Camera.project_id == project_id)
    rows = q.order_by(Camera.id.desc()).all()
    return Resp(data=[_to_out(r) for r in rows])


@router.post("", response_model=Resp)
def create_cam(body: CameraIn, db: Session = Depends(get_db)):
    if not get_plugin(body.plugin_name):
        raise HTTPException(400, f"plugin {body.plugin_name} 不存在")
    cam = Camera(**body.model_dump())
    db.add(cam); db.commit(); db.refresh(cam)
    return Resp(data=_to_out(cam))


@router.put("/{cid}", response_model=Resp)
def update_cam(cid: int, body: CameraIn, db: Session = Depends(get_db)):
    cam = db.get(Camera, cid)
    if not cam: raise HTTPException(404)
    for k, v in body.model_dump().items():
        setattr(cam, k, v)
    db.commit(); db.refresh(cam)
    # 通知 inferencer 重新加载
    _redis.publish("cv:cam:reload", str(cid))
    return Resp(data=_to_out(cam))


@router.delete("/{cid}", response_model=Resp)
def delete_cam(cid: int, db: Session = Depends(get_db)):
    cam = db.get(Camera, cid)
    if not cam: raise HTTPException(404)
    cam.enabled = 0
    db.commit()
    _redis.publish("cv:cam:reload", str(cid))
    db.delete(cam); db.commit()
    return Resp(msg="deleted")


@router.post("/{cid}/start", response_model=Resp)
def start_cam(cid: int, db: Session = Depends(get_db)):
    cam = db.get(Camera, cid)
    if not cam: raise HTTPException(404)
    cam.enabled = 1
    cam.status = "connecting"
    db.commit()
    _redis.publish("cv:cam:reload", str(cid))
    return Resp(msg="启动信号已发出")


@router.post("/{cid}/stop", response_model=Resp)
def stop_cam(cid: int, db: Session = Depends(get_db)):
    cam = db.get(Camera, cid)
    if not cam: raise HTTPException(404)
    cam.enabled = 0
    cam.status = "stopped"
    db.commit()
    _redis.publish("cv:cam:reload", str(cid))
    return Resp(msg="停止信号已发出")


# ---------- MJPEG 流：从 Redis 拉最新帧 ----------
@router.get("/{cid}/mjpeg")
def mjpeg(cid: int):
    key = f"cv:cam:{cid}:frame"

    def gen():
        last_v = b""
        while True:
            data = _redis.get(key)
            if data and data != last_v:
                last_v = data
                yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + data + b"\r\n")
            time.sleep(0.04)

    return StreamingResponse(gen(),
                              media_type="multipart/x-mixed-replace; boundary=frame")


@router.get("/{cid}/snapshot")
def snapshot(cid: int):
    """返回该路当前最新帧（供标定页用）"""
    data = _redis.get(f"cv:cam:{cid}:frame")
    if not data:
        raise HTTPException(503, "no frame yet")
    return Response(content=data, media_type="image/jpeg")

