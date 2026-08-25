"""数据增强任务：用 albumentations 把数据集扩成 N 倍。

为啥要做：
- 工业目标只有 10~50 张原图时，YOLO 直接训练严重过拟合。
- 通过几何/光照/噪声变换合成 200~500 张，原 bbox 同步变换，能显著提升小样本场景效果。

行为：
- 原图保持不动；增强图作为新 Image 写回（默认同一个 dataset，source='augmented'）。
- 原图的 manual / auto_prelabel 标注会被同步变换并复制到增强图（source='augmented' 也用这个 source 区分）。
- 仅处理 bbox 类型标注；polygon/keypoint 这版先跳过。
"""
import os
import hashlib

import cv2
import numpy as np
import albumentations as A

from app.tasks.celery_app import celery_app
from app.core.db import SessionLocal
from app.core.storage import storage
from app.models import Image, Annotation, Dataset, Event


# 标准工业小样本增强组合（保守 + 实用，避免出现幻觉式变换）
def _build_pipeline(strength: str = "medium") -> A.Compose:
    if strength == "light":
        transforms = [
            A.HorizontalFlip(p=0.5),
            A.RandomBrightnessContrast(0.15, 0.15, p=0.5),
            A.HueSaturationValue(8, 10, 8, p=0.3),
        ]
    elif strength == "strong":
        transforms = [
            A.HorizontalFlip(p=0.5),
            A.ShiftScaleRotate(shift_limit=0.08, scale_limit=0.15,
                               rotate_limit=15, border_mode=cv2.BORDER_REFLECT101, p=0.7),
            A.RandomBrightnessContrast(0.3, 0.3, p=0.7),
            A.HueSaturationValue(15, 25, 15, p=0.5),
            A.GaussNoise(var_limit=(10.0, 50.0), p=0.4),
            A.MotionBlur(blur_limit=5, p=0.3),
            A.RandomShadow(p=0.3),
            A.CLAHE(p=0.2),
            A.ColorJitter(0.2, 0.2, 0.2, 0.1, p=0.4),
        ]
    else:  # medium 默认
        transforms = [
            A.HorizontalFlip(p=0.5),
            A.ShiftScaleRotate(shift_limit=0.05, scale_limit=0.1,
                               rotate_limit=8, border_mode=cv2.BORDER_REFLECT101, p=0.6),
            A.RandomBrightnessContrast(0.2, 0.2, p=0.6),
            A.HueSaturationValue(10, 15, 10, p=0.4),
            A.GaussNoise(var_limit=(5.0, 20.0), p=0.3),
            A.MotionBlur(blur_limit=3, p=0.2),
            A.RandomShadow(p=0.2),
            A.ColorJitter(0.15, 0.15, 0.15, 0.05, p=0.3),
        ]
    return A.Compose(
        transforms,
        bbox_params=A.BboxParams(
            format="yolo",
            label_fields=["class_labels"],
            min_visibility=0.3,
            min_area=4,
        ),
    )


@celery_app.task(bind=True, name="augment_dataset")
def augment_dataset(self, dataset_id: int,
                    multiplier: int = 20,
                    strength: str = "medium",
                    target_dataset_id: int | None = None,
                    copy_annotations: bool = True) -> dict:
    """对 dataset 的每张原图做 multiplier 次增强。

    Args:
        dataset_id: 源数据集
        multiplier: 每张原图生成多少张增强图（10 张原图 × 20 = 200 张）
        strength: light / medium / strong
        target_dataset_id: 写到哪个 dataset；不传则写回 dataset_id（同库）
        copy_annotations: 是否把原标注同步变换并写到新图（默认 True）
    """
    db = SessionLocal()
    written = 0
    try:
        src_ds = db.get(Dataset, dataset_id)
        if not src_ds:
            return {"ok": False, "msg": f"dataset {dataset_id} not found"}
        tgt_ds = db.get(Dataset, target_dataset_id) if target_dataset_id else src_ds
        if tgt_ds is None:
            return {"ok": False, "msg": f"target dataset {target_dataset_id} not found"}

        # 仅取"原图"——避免越增强越多
        src_imgs = (db.query(Image)
                      .filter(Image.dataset_id == dataset_id,
                              Image.source != "augmented")
                      .all())
        total = len(src_imgs) * max(1, multiplier)
        if not src_imgs:
            return {"ok": False, "msg": "源数据集没有可用原图"}

        pipeline = _build_pipeline(strength)

        for src in src_imgs:
            # 拉原图
            raw = storage.get_bytes(src.oss_key)
            arr = np.frombuffer(raw, np.uint8)
            img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if img is None:
                continue
            h, w = img.shape[:2]

            # 拉原图的 bbox 标注（manual / auto_prelabel 都带上）
            anns = []
            if copy_annotations:
                anns = (db.query(Annotation)
                          .filter(Annotation.image_id == src.id,
                                  Annotation.type == "bbox")
                          .all())
            # YOLO 格式：(cx,cy,w,h) 归一化
            yolo_bb, labels = [], []
            for a in anns:
                d = a.data or {}
                cx, cy, ww, hh = d.get("cx"), d.get("cy"), d.get("w"), d.get("h")
                # 兜底：若没存 cx/cy 归一化，用 x1/y1/x2/y2 现算
                if cx is None and "x1" in d and src.width and src.height:
                    cx = (d["x1"] + d["x2"]) / 2 / src.width
                    cy = (d["y1"] + d["y2"]) / 2 / src.height
                    ww = (d["x2"] - d["x1"]) / src.width
                    hh = (d["y2"] - d["y1"]) / src.height
                if None in (cx, cy, ww, hh):
                    continue
                # 限制在合法范围
                cx = float(np.clip(cx, 1e-6, 1 - 1e-6))
                cy = float(np.clip(cy, 1e-6, 1 - 1e-6))
                ww = float(np.clip(ww, 1e-6, 1.0))
                hh = float(np.clip(hh, 1e-6, 1.0))
                yolo_bb.append([cx, cy, ww, hh])
                labels.append(a.class_name)

            base_name = os.path.splitext(src.filename)[0]

            for k in range(multiplier):
                try:
                    out = pipeline(image=img, bboxes=yolo_bb, class_labels=labels)
                except Exception as e:
                    print(f"[augment] image {src.id} k={k} failed: {e}", flush=True)
                    continue

                aug_img = out["image"]
                aug_h, aug_w = aug_img.shape[:2]
                ok, buf = cv2.imencode(".jpg", aug_img,
                                       [cv2.IMWRITE_JPEG_QUALITY, 92])
                if not ok:
                    continue
                jpg = buf.tobytes()
                sha = hashlib.sha256(jpg).hexdigest()
                fname = f"{base_name}_aug{k:03d}.jpg"
                key = f"datasets/{tgt_ds.id}/aug/{sha[:8]}_{fname}"
                storage.put_bytes(key, jpg, content_type="image/jpeg")

                meta = {"aug_from_image_id": src.id,
                        "aug_strength": strength,
                        "aug_idx": k}
                new_img = Image(
                    dataset_id=tgt_ds.id, filename=fname, oss_key=key,
                    width=aug_w, height=aug_h, sha256=sha,
                    source="augmented", meta=meta,
                )
                db.add(new_img); db.flush()  # 拿到 id

                # 写增强后的 bbox（保留类名 + 标记为 augmented）
                for (bcx, bcy, bw, bh), cls in zip(out["bboxes"], out["class_labels"]):
                    x1 = (bcx - bw / 2) * aug_w
                    y1 = (bcy - bh / 2) * aug_h
                    x2 = (bcx + bw / 2) * aug_w
                    y2 = (bcy + bh / 2) * aug_h
                    db.add(Annotation(
                        image_id=new_img.id, type="bbox",
                        class_name=cls,
                        data={"cx": bcx, "cy": bcy, "w": bw, "h": bh,
                              "x1": x1, "y1": y1, "x2": x2, "y2": y2},
                        source="augmented",
                        confidence=1.0,
                        created_by="augment",
                    ))

                written += 1
                if written % 20 == 0:
                    db.commit()
                    self.update_state(state="PROGRESS",
                                      meta={"done": written, "total": total})

        # 修正 image_count
        real = (db.query(Image).filter(Image.dataset_id == tgt_ds.id).count())
        tgt_ds.image_count = real

        db.add(Event(type="dataset.augmented", ref_id=tgt_ds.id,
                     payload={"src_dataset": dataset_id,
                              "tgt_dataset": tgt_ds.id,
                              "written": written,
                              "multiplier": multiplier,
                              "strength": strength}))
        db.commit()
        return {"ok": True, "written": written,
                "src_dataset": dataset_id, "tgt_dataset": tgt_ds.id}
    except Exception as e:
        db.rollback()
        import traceback; traceback.print_exc()
        return {"ok": False, "msg": str(e), "written": written}
    finally:
        db.close()

