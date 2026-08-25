"""平台状态 / 事件 / 任务进度查询。"""
import shutil
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.models import Project, Dataset, Image, Annotation, ModelEntry, TrainJob, Event
from app.schemas import Resp
from app.tasks.celery_app import celery_app

router = APIRouter(prefix="/api/system", tags=["system"])


@router.get("/stats", response_model=Resp)
def stats(db: Session = Depends(get_db)):
    return Resp(data={
        "projects": db.query(Project).count(),
        "datasets": db.query(Dataset).count(),
        "images": db.query(Image).count(),
        "annotations": db.query(Annotation).count(),
        "models": db.query(ModelEntry).count(),
        "train_jobs": db.query(TrainJob).count(),
        "disk_free_gb": round(shutil.disk_usage("/").free / 1e9, 2),
    })


@router.get("/events", response_model=Resp)
def list_events(limit: int = 50, db: Session = Depends(get_db)):
    rows = db.query(Event).order_by(Event.id.desc()).limit(limit).all()
    return Resp(data=[
        {"id": r.id, "type": r.type, "ref_id": r.ref_id,
         "payload": r.payload, "created_at": r.created_at}
        for r in rows
    ])


@router.get("/task/{tid}", response_model=Resp)
def task_status(tid: str):
    res = celery_app.AsyncResult(tid)
    return Resp(data={
        "id": tid,
        "state": res.state,
        "info": res.info if isinstance(res.info, dict) else str(res.info or ""),
    })

