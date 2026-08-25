import hashlib
import io

import cv2
import numpy as np
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.storage import storage
from app.models import Image, Dataset, Annotation
from app.schemas import ImageOut, Resp

router = APIRouter(prefix="/api/images", tags=["images"])


@router.post("/upload", response_model=Resp)
async def upload(dataset_id: int, file: UploadFile = File(...),
                 db: Session = Depends(get_db)):
    ds = db.get(Dataset, dataset_id)
    if not ds: raise HTTPException(404, "dataset not found")

    raw = await file.read()
    sha = hashlib.sha256(raw).hexdigest()
    arr = np.frombuffer(raw, np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None: raise HTTPException(400, "解码失败，非图片?")
    h, w = img.shape[:2]

    key = f"datasets/{dataset_id}/upload/{sha[:8]}_{file.filename}"
    storage.put_bytes(key, raw, content_type=file.content_type or "image/jpeg")

    rec = Image(dataset_id=dataset_id, filename=file.filename, oss_key=key,
                width=w, height=h, sha256=sha, source="upload")
    db.add(rec); ds.image_count = (ds.image_count or 0) + 1
    db.commit(); db.refresh(rec)

    out = ImageOut.model_validate(rec)
    out.url = storage.presigned_get(rec.oss_key)
    return Resp(data=out)


@router.get("", response_model=Resp)
def list_images(dataset_id: int, limit: int = 50, offset: int = 0,
                uncertainty: bool = False,
                conf_min: float = 0.3,
                conf_max: float = 0.6,
                db: Session = Depends(get_db)):
    """列出数据集图片。
    uncertainty=True 时进入“难例”视图：只返回有至少一个 auto_prelabel 标注且
    置信度落在 (conf_min, conf_max] 区间的图，按最低置信度升序，让人优先标。
    """
    base = db.query(Image).filter(Image.dataset_id == dataset_id)

    if uncertainty:
        # 子查询：每张图在指定 conf 区间内的 auto_prelabel 数量 + 最低 conf
        sub = (db.query(Annotation.image_id.label("iid"),
                        func.min(Annotation.confidence).label("min_c"),
                        func.count(Annotation.id).label("nc"))
                 .filter(Annotation.source == "auto_prelabel",
                         Annotation.confidence > conf_min,
                         Annotation.confidence <= conf_max)
                 .group_by(Annotation.image_id)
                 .subquery())
        
        # 获取总数
        total = db.query(func.count(sub.c.iid)).scalar() or 0
        
        rows = (base.join(sub, sub.c.iid == Image.id)
                    .add_columns(sub.c.min_c, sub.c.nc)
                    .order_by(sub.c.min_c.asc())
                    .limit(limit).offset(offset).all())
        # rows 是 [(Image, min_c, nc), ...]
        if not rows:
            return Resp(data=[], total=total)
        ids = [r[0].id for r in rows]
        ann_map = dict(
            db.query(Annotation.image_id, func.count(Annotation.id))
              .filter(Annotation.image_id.in_(ids))
              .group_by(Annotation.image_id).all()
        )
        out = []
        for img, min_c, _ in rows:
            o = ImageOut.model_validate(img)
            o.url = storage.presigned_get(img.oss_key)
            o.ann_count = int(ann_map.get(img.id, 0))
            o.min_conf = float(min_c) if min_c is not None else None
            out.append(o)
        return Resp(data=out, total=total)

    # 普通视图（按 id desc）
    # 获取总数
    total = base.count()
    
    rows = base.order_by(Image.id.desc()).limit(limit).offset(offset).all()
    if not rows:
        return Resp(data=[], total=total)

    ids = [r.id for r in rows]
    ann_map = dict(
        db.query(Annotation.image_id, func.count(Annotation.id))
          .filter(Annotation.image_id.in_(ids))
          .group_by(Annotation.image_id).all()
    )
    # 顺便算 AI 最低 conf，方便前端展示徽标（不强求）
    minc_map = dict(
        db.query(Annotation.image_id, func.min(Annotation.confidence))
          .filter(Annotation.image_id.in_(ids),
                  Annotation.source == "auto_prelabel")
          .group_by(Annotation.image_id).all()
    )

    out = []
    for r in rows:
        o = ImageOut.model_validate(r)
        o.url = storage.presigned_get(r.oss_key)
        o.ann_count = int(ann_map.get(r.id, 0))
        mc = minc_map.get(r.id)
        o.min_conf = float(mc) if mc is not None else None
        out.append(o)
    return Resp(data=out, total=total)


@router.get("/{iid}", response_model=Resp)
def get_image(iid: int, db: Session = Depends(get_db)):
    r = db.get(Image, iid)
    if not r: raise HTTPException(404)
    o = ImageOut.model_validate(r)
    o.url = storage.presigned_get(r.oss_key)
    o.ann_count = db.query(func.count(Annotation.id)).filter(
        Annotation.image_id == r.id).scalar() or 0
    return Resp(data=o)


@router.delete("/{iid}", response_model=Resp)
def delete_image(iid: int, db: Session = Depends(get_db)):
    r = db.get(Image, iid)
    if not r: raise HTTPException(404)
    ds = db.get(Dataset, r.dataset_id)
    try:
        storage.remove(r.oss_key)
    except Exception as e:
        print(f"⚠️ 删除 OSS 对象失败: {e}")
    db.delete(r)
    if ds and (ds.image_count or 0) > 0:
        ds.image_count = ds.image_count - 1
    db.commit()
    return Resp(msg="deleted")

