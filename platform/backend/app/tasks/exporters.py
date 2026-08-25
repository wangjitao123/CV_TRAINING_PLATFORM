"""把 platform 的数据集（DB + MinIO）导出成训练可用的本地目录格式。

按 project.type 不同，导出格式不同：
  detection      → YOLO detect: images/{train,val} + labels/{train,val} (cls cx cy w h)
  segmentation   → YOLO seg:    images/{train,val} + labels/{train,val} (cls x1 y1 x2 y2 ...归一化多边形)
  classification → ImageFolder: train/<cls>/*.jpg, val/<cls>/*.jpg
  video_action   → CSV:         videos/*.mp4 + clips.csv (path, start, end, label_id)

返回 (data_yaml_or_dir, classes)。
"""
import csv
import os

import yaml

from app.core.storage import storage
from app.models import Image, VideoClip


# ============================================================
# 通用工具
# ============================================================
def _collect_classes(images, ann_filter=None) -> list[str]:
    s = set()
    for img in images:
        for a in img.annotations:
            if ann_filter and not ann_filter(a):
                continue
            if a.class_name:
                s.add(a.class_name)
    return sorted(s) or ["object"]


def _split_n_val(n: int, val_ratio: float) -> int:
    """决定前 n_val 张作为 val。
    - n < 2 时无法分 val，全部进 train（ultralytics 训练时可能 warning，但不会硬失败到 val 加载错误）。
    - n >= 2 时至少给 val 1 张、train 1 张。
    """
    if n < 2:
        return 0
    n_val = max(1, int(round(n * val_ratio)))
    return min(n_val, n - 1)


# ============================================================
# 1) 对象检测
# ============================================================
def export_detection(db, dataset_id, work_dir, val_ratio=0.2):
    img_train = os.path.join(work_dir, "images/train"); os.makedirs(img_train, exist_ok=True)
    img_val   = os.path.join(work_dir, "images/val");   os.makedirs(img_val, exist_ok=True)
    lbl_train = os.path.join(work_dir, "labels/train"); os.makedirs(lbl_train, exist_ok=True)
    lbl_val   = os.path.join(work_dir, "labels/val");   os.makedirs(lbl_val, exist_ok=True)

    imgs_all = db.query(Image).filter(Image.dataset_id == dataset_id).all()
    # 只导出有 bbox 标注的图
    imgs = [im for im in imgs_all if any(a.type == "bbox" for a in im.annotations)]
    if not imgs:
        raise RuntimeError(f"dataset {dataset_id} 没有任何 bbox 标注，无法训练 detection")

    classes = _collect_classes(imgs, lambda a: a.type == "bbox")
    cls2id = {c: i for i, c in enumerate(classes)}

    n_val = _split_n_val(len(imgs), val_ratio)
    for i, img in enumerate(imgs):
        is_val = i < n_val
        img_dir = img_val if is_val else img_train
        lbl_dir = lbl_val if is_val else lbl_train

        with open(os.path.join(img_dir, img.filename), "wb") as f:
            f.write(storage.get_bytes(img.oss_key))
        lp = os.path.join(lbl_dir, os.path.splitext(img.filename)[0] + ".txt")
        # 用 (cid, cx, cy, w, h) 元组去重，避免同一目标多次预标累加
        seen_lines = set()
        with open(lp, "w") as f:
            for a in img.annotations:
                if a.type != "bbox": continue
                d = a.data or {}
                if "cx" not in d: continue
                cid = cls2id.get(a.class_name, 0)
                key = (cid, round(float(d['cx']), 4), round(float(d['cy']), 4),
                       round(float(d['w']), 4), round(float(d['h']), 4))
                if key in seen_lines:
                    continue
                seen_lines.add(key)
                f.write(f"{cid} {d['cx']:.6f} {d['cy']:.6f} {d['w']:.6f} {d['h']:.6f}\n")

    # n_val=0 时 val 目录为空，给它复制一份 train 兜底，避免 ultralytics 报错
    if n_val == 0:
        import shutil
        for src_img in os.listdir(img_train):
            shutil.copy2(os.path.join(img_train, src_img), os.path.join(img_val, src_img))
        for src_lbl in os.listdir(lbl_train):
            shutil.copy2(os.path.join(lbl_train, src_lbl), os.path.join(lbl_val, src_lbl))

    yaml_path = os.path.join(work_dir, "data.yaml")
    with open(yaml_path, "w", encoding="utf-8") as f:
        yaml.safe_dump({"path": work_dir, "train": "images/train", "val": "images/val",
                        "nc": len(classes), "names": classes}, f, allow_unicode=True)
    return yaml_path, classes


# ============================================================
# 2) 图像分割（YOLO-seg 格式）
#    每行：cls x1 y1 x2 y2 ... 多边形点（归一化到 [0,1]）
# ============================================================
def export_segmentation(db, dataset_id, work_dir, val_ratio=0.2):
    img_train = os.path.join(work_dir, "images/train"); os.makedirs(img_train, exist_ok=True)
    img_val   = os.path.join(work_dir, "images/val");   os.makedirs(img_val, exist_ok=True)
    lbl_train = os.path.join(work_dir, "labels/train"); os.makedirs(lbl_train, exist_ok=True)
    lbl_val   = os.path.join(work_dir, "labels/val");   os.makedirs(lbl_val, exist_ok=True)

    imgs_all = db.query(Image).filter(Image.dataset_id == dataset_id).all()
    imgs = [im for im in imgs_all if any(a.type == "polygon" for a in im.annotations)]
    if not imgs:
        raise RuntimeError(f"dataset {dataset_id} 没有 polygon 标注，无法训练 segmentation")

    classes = _collect_classes(imgs, lambda a: a.type in ("polygon", "mask"))
    cls2id = {c: i for i, c in enumerate(classes)}

    n_val = _split_n_val(len(imgs), val_ratio)
    for i, img in enumerate(imgs):
        is_val = i < n_val
        img_dir = img_val if is_val else img_train
        lbl_dir = lbl_val if is_val else lbl_train

        with open(os.path.join(img_dir, img.filename), "wb") as f:
            f.write(storage.get_bytes(img.oss_key))
        lp = os.path.join(lbl_dir, os.path.splitext(img.filename)[0] + ".txt")
        W, H = img.width or 1, img.height or 1
        with open(lp, "w") as f:
            for a in img.annotations:
                if a.type != "polygon": continue
                pts = (a.data or {}).get("points") or []
                if len(pts) < 3: continue
                cid = cls2id.get(a.class_name, 0)
                # 归一化：data.points 默认是像素坐标 [(x,y), ...]
                flat = []
                for x, y in pts:
                    flat.append(f"{x / W:.6f}"); flat.append(f"{y / H:.6f}")
                f.write(f"{cid} " + " ".join(flat) + "\n")

    if n_val == 0:
        import shutil
        for src_img in os.listdir(img_train):
            shutil.copy2(os.path.join(img_train, src_img), os.path.join(img_val, src_img))
        for src_lbl in os.listdir(lbl_train):
            shutil.copy2(os.path.join(lbl_train, src_lbl), os.path.join(lbl_val, src_lbl))

    yaml_path = os.path.join(work_dir, "data.yaml")
    with open(yaml_path, "w", encoding="utf-8") as f:
        yaml.safe_dump({"path": work_dir, "train": "images/train", "val": "images/val",
                        "nc": len(classes), "names": classes,
                        "task": "segment"}, f, allow_unicode=True)
    return yaml_path, classes


# ============================================================
# 3) 图像分类（ImageFolder 结构）
#    train/<class_name>/xxx.jpg, val/<class_name>/xxx.jpg
# ============================================================
def export_classification(db, dataset_id, work_dir, val_ratio=0.2):
    train_root = os.path.join(work_dir, "train")
    val_root   = os.path.join(work_dir, "val")

    imgs_all = db.query(Image).filter(Image.dataset_id == dataset_id).all()
    imgs = [im for im in imgs_all
            if any(a.type == "classification" for a in im.annotations)]
    if not imgs:
        raise RuntimeError(f"dataset {dataset_id} 没有分类标注，无法训练 classification")
    classes = _collect_classes(imgs, lambda a: a.type == "classification")

    for c in classes:
        os.makedirs(os.path.join(train_root, c), exist_ok=True)
        os.makedirs(os.path.join(val_root, c), exist_ok=True)

    n_val = _split_n_val(len(imgs), val_ratio)
    for i, img in enumerate(imgs):
        # 取第一个分类标签作为该图类别
        cls_name = next((a.class_name for a in img.annotations
                         if a.type == "classification"), None)
        if not cls_name: continue
        is_val = i < n_val
        root = val_root if is_val else train_root
        out = os.path.join(root, cls_name, img.filename)
        with open(out, "wb") as f:
            f.write(storage.get_bytes(img.oss_key))
        # n_val=0 时，把同一份也放进 val 兜底
        if n_val == 0:
            import shutil
            shutil.copy2(out, os.path.join(val_root, cls_name, img.filename))

    # YOLO classify 直接吃这个目录路径（不需要 yaml）
    return work_dir, classes


# ============================================================
# 4) 行为识别（视频片段）
#    videos/xxx.mp4 + clips.csv: video_path, start_sec, end_sec, label
# ============================================================
def export_video_action(db, dataset_id, work_dir, val_ratio=0.2):
    vdir = os.path.join(work_dir, "videos"); os.makedirs(vdir, exist_ok=True)

    clips = (db.query(VideoClip)
              .filter(VideoClip.dataset_id == dataset_id)
              .all())
    classes = sorted({c.label for c in clips if c.label}) or ["unknown"]
    cls2id = {c: i for i, c in enumerate(classes)}

    # 视频去重落盘
    seen = {}
    for c in clips:
        if c.video_oss_key not in seen:
            local = os.path.join(vdir, os.path.basename(c.video_oss_key))
            with open(local, "wb") as f:
                f.write(storage.get_bytes(c.video_oss_key))
            seen[c.video_oss_key] = local

    # 划分 train/val
    n_val = _split_n_val(len(clips), val_ratio)
    train_csv = os.path.join(work_dir, "train.csv")
    val_csv   = os.path.join(work_dir, "val.csv")
    with open(train_csv, "w", newline="") as ftr, open(val_csv, "w", newline="") as fv:
        wr_t = csv.writer(ftr); wr_v = csv.writer(fv)
        for col in (wr_t, wr_v):
            col.writerow(["video_path", "start_sec", "end_sec", "label_id", "label"])
        for i, c in enumerate(clips):
            row = [seen[c.video_oss_key], c.start_sec, c.end_sec,
                   cls2id.get(c.label, 0), c.label]
            (wr_v if i < n_val else wr_t).writerow(row)

    return work_dir, classes


# ============================================================
# Dispatcher
# ============================================================
EXPORTERS = {
    "detection":      export_detection,
    "segmentation":   export_segmentation,
    "classification": export_classification,
    "video_action":   export_video_action,
}


def export_dataset(task_type: str, db, dataset_id: int, work_dir: str,
                    val_ratio: float = 0.2):
    fn = EXPORTERS.get(task_type)
    if not fn:
        raise ValueError(f"不支持的任务类型 {task_type}，可选 {list(EXPORTERS)}")
    return fn(db, dataset_id, work_dir, val_ratio)

