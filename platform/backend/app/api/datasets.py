import os
import hashlib

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.storage import storage
from app.models import Dataset, Project, Image
from app.schemas import DatasetIn, DatasetOut, Resp

router = APIRouter(prefix="/api/datasets", tags=["datasets"])


def _refresh_image_count(db: Session, ds: Dataset) -> Dataset:
    """以 images 表实际数量为准回填 dataset.image_count，自愈历史 drift。"""
    real = db.query(func.count(Image.id)).filter(Image.dataset_id == ds.id).scalar() or 0
    if (ds.image_count or 0) != real:
        ds.image_count = real
        db.commit()
    return ds


@router.post("", response_model=Resp)
def create_dataset(body: DatasetIn, db: Session = Depends(get_db)):
    if not db.get(Project, body.project_id):
        raise HTTPException(404, "project not found")
    ds = Dataset(project_id=body.project_id, name=body.name, description=body.description)
    db.add(ds); db.commit(); db.refresh(ds)
    return Resp(data=DatasetOut.model_validate(ds))


@router.get("", response_model=Resp)
def list_datasets(project_id: int | None = None, db: Session = Depends(get_db)):
    q = db.query(Dataset)
    if project_id:
        q = q.filter(Dataset.project_id == project_id)
    rows = q.order_by(Dataset.id.desc()).all()

    # 一次性按 dataset_id 聚合 images，纠正每个 dataset 的 image_count
    if rows:
        cnt_map = dict(
            db.query(Image.dataset_id, func.count(Image.id))
              .filter(Image.dataset_id.in_([r.id for r in rows]))
              .group_by(Image.dataset_id).all()
        )
        dirty = False
        for r in rows:
            real = int(cnt_map.get(r.id, 0))
            if (r.image_count or 0) != real:
                r.image_count = real
                dirty = True
        if dirty:
            db.commit()

    return Resp(data=[DatasetOut.model_validate(r) for r in rows])


@router.get("/{did}", response_model=Resp)
def get_dataset(did: int, db: Session = Depends(get_db)):
    ds = db.get(Dataset, did)
    if not ds: raise HTTPException(404)
    _refresh_image_count(db, ds)
    return Resp(data=DatasetOut.model_validate(ds))


@router.delete("/{did}", response_model=Resp)
def delete_dataset(did: int, db: Session = Depends(get_db)):
    ds = db.get(Dataset, did)
    if not ds: raise HTTPException(404)
    db.delete(ds); db.commit()
    return Resp(msg="deleted")


# ---- 触发：从视频抽帧（传路径/RTSP/HTTP 流地址） ----
@router.post("/{did}/extract_frames", response_model=Resp)
def extract_frames(did: int, source: str, frame_stride: int = 30, max_save: int = 500,
                   db: Session = Depends(get_db)):
    """传入 source（容器内路径 / RTSP / HTTP 流地址），交给 worker 抽帧。

    适合 RTSP 摄像头流或 worker 容器已能访问到的文件路径。
    若想上传本地视频文件，请用 /extract_frames_upload 接口。
    """
    if not db.get(Dataset, did):
        raise HTTPException(404)
    from app.tasks.extract_frames_task import extract_frames as task
    r = task.delay(did, source, frame_stride, max_save)
    return Resp(data={"task_id": r.id})


# ---- 触发：从上传的视频文件抽帧（像图片上传一样，无需容器内路径） ----
@router.post("/{did}/extract_frames_upload", response_model=Resp)
async def extract_frames_upload(
    did: int,
    file: UploadFile = File(...),
    frame_stride: int = Form(30),
    max_save: int = Form(500),
    db: Session = Depends(get_db),
):
    """上传本地视频文件直接抽帧，和图片上传一样不需要填容器路径。

    流程：视频字节 → 存 MinIO 临时对象 → 把 MinIO key 交给 worker
    （worker 用 storage.client 走 minio_endpoint 内部地址下载，不走预签名 URL，
     避免 worker 容器内 localhost 连不通 MinIO；抽完会删除该临时对象）。
    """
    if not db.get(Dataset, did):
        raise HTTPException(404)
    raw = await file.read()
    if not raw:
        raise HTTPException(400, "空文件")
    # 限制 500MB，避免 worker 跑太久
    if len(raw) > 500 * 1024 * 1024:
        raise HTTPException(413, "视频过大（>500MB），请裁剪后再上传")
    sha = hashlib.sha256(raw).hexdigest()[:16]
    suffix = os.path.splitext(file.filename or "v.mp4")[1] or ".mp4"
    key = f"temp/videos/{sha}{suffix}"
    storage.put_bytes(key, raw, content_type=file.content_type or "video/mp4")
    # 直接传 MinIO key 给 worker，worker 用内部地址（minio_endpoint）下载，
    # 不走预签名 URL，避免 worker 容器内 localhost 连不通 MinIO
    from app.tasks.extract_frames_task import extract_frames as task
    r = task.delay(did, None, frame_stride, max_save, key)
    return Resp(data={"task_id": r.id, "video_key": key})


# ---- 触发：数据增强（小样本扩充） ----
@router.post("/{did}/augment", response_model=Resp)
def augment(did: int,
            multiplier: int = 20,
            strength: str = "medium",       # light / medium / strong
            target_dataset_id: int | None = None,
            copy_annotations: bool = True,
            db: Session = Depends(get_db)):
    """对数据集做 albumentations 增强。
    - multiplier: 每张原图生成多少张（10×20=200）
    - strength:   light/medium/strong，默认 medium
    - target_dataset_id: 不传 = 写回当前数据集；传别的就分流到新数据集
    - copy_annotations: 是否同步把已有 bbox 标注随图变换
    """
    ds = db.get(Dataset, did)
    if not ds: raise HTTPException(404)
    if target_dataset_id and not db.get(Dataset, target_dataset_id):
        raise HTTPException(404, "target dataset not found")
    if multiplier < 1 or multiplier > 100:
        raise HTTPException(400, "multiplier 必须在 1~100 之间")
    if strength not in ("light", "medium", "strong"):
        raise HTTPException(400, "strength 必须是 light/medium/strong")

    from app.tasks.augment_task import augment_dataset as task
    r = task.delay(did, multiplier, strength, target_dataset_id, copy_annotations)
    return Resp(data={"task_id": r.id, "src_dataset": did,
                      "target_dataset_id": target_dataset_id or did,
                      "multiplier": multiplier, "strength": strength})


# ---- 触发：AI 预标 ----
@router.post("/{did}/prelabel", response_model=Resp)
def prelabel(did: int,
             model_path: str = "yolov8n.pt",
             conf: float = 0.25,
             model_id: int | None = None,
             class_names: str = "",   # 逗号分隔，如 "安全帽,反光背心,手套"
             db: Session = Depends(get_db)):
    """触发 AI 预标。
    - 选自训模型：传 model_id（优先级最高）
    - 用 COCO 检测：model_path='yolov8n.pt'，class_names 留空（默认全部 80 类）或传 'person'
    - 用 YOLO-World 开放词汇：model_path='yolov8s-worldv2.pt'，class_names 传你想要的标签
    """
    if not db.get(Dataset, did):
        raise HTTPException(404)
    names = [s.strip() for s in class_names.split(",") if s.strip()] or None

    from app.tasks.prelabel_task import prelabel_dataset as task
    r = task.delay(did, model_path, None, conf, model_id, names)
    return Resp(data={"task_id": r.id, "model_id": model_id,
                      "class_names": names, "model_path": model_path})


# ---- 数据集已有的类名（前端预填用） ----
@router.get("/{did}/used_classes", response_model=Resp)
def used_classes(did: int, db: Session = Depends(get_db)):
    from app.models import Image, Annotation
    from sqlalchemy import distinct
    rows = (db.query(distinct(Annotation.class_name))
              .join(Image, Image.id == Annotation.image_id)
              .filter(Image.dataset_id == did,
                      Annotation.class_name.isnot(None))
              .all())
    classes = sorted({r[0] for r in rows if r[0]})
    return Resp(data={"classes": classes})


# ---- 把数据集导入到 Label Studio ----
@router.post("/{did}/push_to_labelstudio", response_model=Resp)
def push_to_ls(did: int, db: Session = Depends(get_db)):
    from app.core.labelstudio import ls_client
    from app.core.storage import storage
    from app.models import Image, Project, Annotation

    ds = db.get(Dataset, did)
    if not ds: raise HTTPException(404)
    proj = db.get(Project, ds.project_id)
    if not proj.ls_project_id:
        raise HTTPException(400, "项目未关联 Label Studio")

    imgs = db.query(Image).filter(Image.dataset_id == did).all()
    if not imgs:
        return Resp(data={"imported": 0, "ls_response": None})

    # 一次拉出所有 auto_prelabel 标注，按 image_id 分组
    ann_rows = (db.query(Annotation)
                  .filter(Annotation.image_id.in_([i.id for i in imgs]),
                          Annotation.source == "auto_prelabel",
                          Annotation.type == "bbox")
                  .all())
    ann_map: dict[int, list[Annotation]] = {}
    for a in ann_rows:
        ann_map.setdefault(a.image_id, []).append(a)

    # 推送前先确保 LS 项目的 RectangleLabels 里包含本次会用到的全部类名，
    # 否则 LS 只会画框、不显示标签名（旧问题：除 person 外其它类无 label）。
    wanted_classes = sorted({(a.class_name or "").strip()
                             for a in ann_rows if (a.class_name or "").strip()})
    added_labels: list[str] = []
    if wanted_classes:
        try:
            added_labels, _ = ls_client.ensure_rectangle_labels(
                proj.ls_project_id, wanted_classes
            )
            if added_labels:
                print(f"✅ 已向 LS 项目 {proj.ls_project_id} 追加标签: {added_labels}")
        except Exception as e:
            print(f"⚠️ 同步 LS label_config 失败（预标会被推送但可能无名）: {e}")

    items = []
    for img in imgs:
        url = storage.presigned_get(img.oss_key, expires_seconds=3600 * 24 * 7)
        task = {"data": {"image": url, "_meta": {"image_id": img.id}}}

        # 把 AI 预标转成 LS predictions（rectanglelabels）
        anns = ann_map.get(img.id, [])
        if anns:
            results = []
            scores = []
            for a in anns:
                d = a.data or {}
                # data 里既有归一化 cx/cy/w/h 也有像素 x1/y1/x2/y2，优先用归一化
                cx, cy = d.get("cx"), d.get("cy")
                w, h = d.get("w"), d.get("h")
                if cx is None or cy is None or w is None or h is None:
                    continue
                x_pct = max(0.0, (cx - w / 2) * 100)
                y_pct = max(0.0, (cy - h / 2) * 100)
                w_pct = w * 100
                h_pct = h * 100
                results.append({
                    "from_name": "label",
                    "to_name": "image",
                    "type": "rectanglelabels",
                    "original_width": img.width,
                    "original_height": img.height,
                    "image_rotation": 0,
                    "value": {
                        "x": x_pct, "y": y_pct,
                        "width": w_pct, "height": h_pct,
                        "rectanglelabels": [a.class_name or "object"],
                    },
                })
                scores.append(float(a.confidence or 0))
            if results:
                task["predictions"] = [{
                    "model_version": "auto_prelabel",
                    "score": (sum(scores) / len(scores)) if scores else 0.0,
                    "result": results,
                }]

        items.append(task)

    res = ls_client.import_tasks(proj.ls_project_id, items)
    pred_count = sum(1 for it in items if it.get("predictions"))
    return Resp(data={"imported": len(items),
                      "with_predictions": pred_count,
                      "added_labels": added_labels,
                      "ls_response": res})

