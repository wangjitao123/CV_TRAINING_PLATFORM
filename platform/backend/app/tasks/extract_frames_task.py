"""异步从视频里抽帧 → 上传 MinIO → 入 images 表。

封装了原 gate_train/1_extract_frames.py 的逻辑，使其作为后台任务运行。
"""
import os
import tempfile
import hashlib
import cv2

from app.tasks.celery_app import celery_app
from app.core.db import SessionLocal
from app.core.storage import storage
from app.models import Image, Dataset, Event


@celery_app.task(bind=True, name="extract_frames")
def extract_frames(self, dataset_id: int, source: str = None,
                   frame_stride: int = 30, max_save: int = 500,
                   video_key: str = None) -> dict:
    """
    视频来源（三选一，优先级：video_key > source）:
      - video_key: MinIO 对象 key（前端上传走这条路）。用 storage.client 从
        MinIO 内部地址（minio_endpoint）流式下载，不走预签名 URL，避免
        worker 容器内 localhost 连不通 MinIO 的问题。
      - source: 容器内可访问的视频文件路径 / RTSP 流地址，直接交给 cv2。
      - source: http(s) 地址，先 requests 下载到临时文件再交给 cv2（兼容旧调用）。
    """
    db = SessionLocal()
    saved = 0
    tmp_video = None  # 若下载了临时视频文件，结束时删除
    try:
        ds = db.get(Dataset, dataset_id)
        if not ds:
            return {"ok": False, "msg": "dataset not found"}

        # 1) 优先：从 MinIO 内部直拉（worker 与 minio 同一 docker 网络，走 minio_endpoint）
        # 2) 其次：http(s) 源先下载到本地临时文件
        # 3) 最后：本地路径/RTSP 直接交给 cv2
        video_path = source
        if video_key:
            try:
                obj = storage.client.get_object(storage.bucket, video_key)
                fd, tmp_video = tempfile.mkstemp(suffix=".mp4")
                os.close(fd)
                with open(tmp_video, "wb") as f:
                    for chunk in obj.stream(1024 * 1024):
                        f.write(chunk)
                obj.close(); obj.release_conn()
                video_path = tmp_video
            except Exception as e:
                return {"ok": False, "msg": f"download from minio failed: {e}"}
        elif source and (source.startswith("http://") or source.startswith("https://")):
            import requests
            try:
                resp = requests.get(source, stream=True, timeout=60)
                resp.raise_for_status()
                fd, tmp_video = tempfile.mkstemp(suffix=".mp4")
                os.close(fd)
                with open(tmp_video, "wb") as f:
                    for chunk in resp.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            f.write(chunk)
                video_path = tmp_video
            except Exception as e:
                return {"ok": False, "msg": f"download failed: {e}"}
        elif not source:
            return {"ok": False, "msg": "no source or video_key provided"}

        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return {"ok": False, "msg": f"cannot open: {video_key or source}"}

        i = 0
        while saved < max_save:
            ret, frame = cap.read()
            if not ret:
                break
            if i % frame_stride == 0:
                # 写临时文件 → 上传 MinIO
                fd, tmp = tempfile.mkstemp(suffix=".jpg")
                os.close(fd)
                cv2.imwrite(tmp, frame)
                with open(tmp, "rb") as f:
                    raw = f.read()
                os.unlink(tmp)

                sha = hashlib.sha256(raw).hexdigest()
                fname = f"frame_{saved:05d}.jpg"
                key = f"datasets/{dataset_id}/raw/{sha[:8]}_{fname}"
                storage.put_bytes(key, raw, content_type="image/jpeg")

                h, w = frame.shape[:2]
                img = Image(
                    dataset_id=dataset_id, filename=fname, oss_key=key,
                    width=w, height=h, sha256=sha, source="video_extract",
                )
                db.add(img)
                saved += 1
                if saved % 20 == 0:
                    self.update_state(state="PROGRESS",
                                      meta={"saved": saved, "max": max_save})
            i += 1

        cap.release()
        if tmp_video and os.path.exists(tmp_video):
            try:
                os.unlink(tmp_video)
            except OSError:
                pass
        # 清理 MinIO 临时视频对象，避免占用存储
        if video_key:
            try:
                storage.remove(video_key)
            except Exception:
                pass
        ds.image_count = (ds.image_count or 0) + saved
        db.add(Event(type="dataset.frames_extracted",
                     ref_id=dataset_id,
                     payload={"saved": saved, "source": source}))
        db.commit()
        return {"ok": True, "saved": saved}
    except Exception as e:
        db.rollback()
        return {"ok": False, "msg": str(e), "saved": saved}
    finally:
        db.close()

