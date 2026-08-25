"""视频片段管理（行为识别专用）。

工作流：
  1. POST /upload   上传视频文件到 MinIO（不抽帧，保留时序）
  2. 视频被推到 Label Studio（video_action 模板）
  3. 用户在 LS 时间轴上拖出片段 + 选标签
  4. POST /api/annotations/sync_from_ls/{project_id} 把片段拉回 video_clips 表
  5. 训练时 exporters.export_video_action 用这张表生成 train.csv
"""
import os
import tempfile
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.storage import storage
from app.core.labelstudio import ls_client
from app.models import VideoClip, Dataset, Project
from app.schemas import Resp

router = APIRouter(prefix="/api/videos", tags=["videos"])


@router.post("/upload", response_model=Resp)
async def upload_video(dataset_id: int, file: UploadFile = File(...),
                       db: Session = Depends(get_db)):
    """上传视频到 MinIO，作为待标注素材。

    与图片上传不同：视频上传后**不立刻**生成 video_clips 记录，
    用户在 Label Studio 标完时间轴后，由 sync_from_ls 同步生成片段。
    """
    ds = db.get(Dataset, dataset_id)
    if not ds: raise HTTPException(404, "dataset not found")

    raw = await file.read()
    fname = file.filename or f"video_{int(datetime.utcnow().timestamp())}.mp4"
    key = f"datasets/{dataset_id}/videos/{fname}"
    storage.put_bytes(key, raw, file.content_type or "video/mp4")

    # 直接推到 Label Studio（如果项目类型是 video_action）
    proj = db.get(Project, ds.project_id)
    pushed_to_ls = False
    if proj and proj.type == "video_action" and proj.ls_project_id and ls_client.token:
        try:
            url = storage.presigned_get(key, expires_seconds=30 * 86400)
            ls_client.import_tasks(proj.ls_project_id, [{
                "video": url,
                "_meta": {
                    "dataset_id": dataset_id,
                    "video_oss_key": key,
                    "filename": fname,
                },
            }])
            pushed_to_ls = True
        except Exception as e:
            print(f"⚠️ 推 LS 失败：{e}")

    return Resp(data={"oss_key": key, "filename": fname, "pushed_to_ls": pushed_to_ls})


@router.get("/clips", response_model=Resp)
def list_clips(dataset_id: int, db: Session = Depends(get_db)):
    rows = (db.query(VideoClip)
              .filter(VideoClip.dataset_id == dataset_id)
              .order_by(VideoClip.id.desc())
              .all())
    return Resp(data=[{
        "id": r.id, "video_oss_key": r.video_oss_key, "filename": r.filename,
        "start_sec": r.start_sec, "end_sec": r.end_sec, "label": r.label,
        "split": r.split, "source": r.source, "created_at": r.created_at,
    } for r in rows])


@router.delete("/clips/{cid}", response_model=Resp)
def delete_clip(cid: int, db: Session = Depends(get_db)):
    c = db.get(VideoClip, cid)
    if not c: raise HTTPException(404)
    db.delete(c); db.commit()
    return Resp(msg="deleted")

