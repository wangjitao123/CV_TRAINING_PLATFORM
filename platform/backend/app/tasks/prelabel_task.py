"""AI 预标注任务：用 YOLO 模型把数据集里的图自动标，写回 annotations 表。

支持三种用法：
  1) 选平台模型库里的模型（model_id）→ 拉权重做预测
  2) 用本地内置/自动下载的权重（model_path，例如 'yolov8n.pt'）
  3) 用 YOLO-World（model_path 含 'world' 或 显式 use_world=True）+ class_names
     做开放词汇检测（无需训练，直接用文本提示）

class_names 语义：
  - 普通模型：作为白名单，按 model.names 反查 id 过滤
  - YOLO-World：作为待检测的目标文本类
"""
import os
import re
import tempfile

from app.tasks.celery_app import celery_app
from app.core.db import SessionLocal
from app.core.storage import storage
from app.models import Image, Annotation, Event, ModelEntry


# YOLO-World 用的 OpenAI CLIP 是英文训练的，对中文 prompt 基本失效。
# 这里维护一个常见工地/安防场景的中→英映射，遇到中文类名时自动用英文 prompt 给 CLIP，
# 但写回数据库 / Label Studio 时仍然保留用户输入的原始中文 class_name。
ZH2EN_PROMPT = {
    # 人 / 通用
    "人": "person",
    "行人": "person",
    "工人": "worker person",
    # PPE
    "安全帽": "hard hat",
    "头盔": "helmet",
    "帽子": "hat",
    "反光背心": "reflective safety vest",
    "反光衣": "reflective safety vest",
    "工服": "work uniform",
    "手套": "gloves",
    "口罩": "face mask",
    "护目镜": "safety goggles",
    "安全鞋": "safety shoes",
    # 行为/物品
    "手机": "cell phone",
    "烟": "cigarette",
    "香烟": "cigarette",
    "火焰": "fire flame",
    "明火": "fire flame",
    "烟雾": "smoke",
    "车辆": "vehicle car",
    "汽车": "car",
    "卡车": "truck",
    "叉车": "forklift",
    "摩托车": "motorcycle",
    "自行车": "bicycle",
    "狗": "dog",
    "猫": "cat",
}


def _to_clip_prompts(names: list[str]) -> tuple[list[str], list[str]]:
    """返回 (送给 CLIP 的英文 prompt, 落库展示用的原始名)。
    若元素已是英文/带空格的 prompt，原样使用；中文则查表，没查到时简单去掉空白后保留原样
    （CLIP 见到中文也不会爆，但通常召回为 0）。
    """
    display: list[str] = []
    prompts: list[str] = []
    for n in names:
        n = (n or "").strip()
        if not n:
            continue
        display.append(n)
        if re.search(r"[\u4e00-\u9fff]", n):
            prompts.append(ZH2EN_PROMPT.get(n, n))
        else:
            prompts.append(n)
    return prompts, display


def _load_weight_from_registry(db, model_id: int) -> str:
    m = db.get(ModelEntry, model_id)
    if not m:
        raise RuntimeError(f"model_id={model_id} 不存在")
    if not m.weight_oss_key:
        raise RuntimeError(f"model {m.name} 没有权重文件")
    raw = storage.get_bytes(m.weight_oss_key)
    fd, tmp = tempfile.mkstemp(suffix=".pt"); os.close(fd)
    with open(tmp, "wb") as f:
        f.write(raw)
    return tmp


@celery_app.task(bind=True, name="prelabel_dataset")
def prelabel_dataset(self, dataset_id: int,
                     model_path: str = "yolov8n.pt",
                     class_filter: list[int] | None = None,
                     conf: float = 0.25,
                     model_id: int | None = None,
                     class_names: list[str] | None = None) -> dict:
    """对 dataset 下所有图跑预测，写入 annotations(source='auto_prelabel')。"""
    from app.core.torch_compat import patch_torch_load_for_ultralytics
    patch_torch_load_for_ultralytics()
    from ultralytics import YOLO

    db = SessionLocal()
    done = 0
    tmp_weight = None
    try:
        # ---- 加载权重 ----
        if model_id:
            tmp_weight = _load_weight_from_registry(db, model_id)
            weight_path = tmp_weight
        else:
            weight_path = model_path

        is_world = "world" in os.path.basename(weight_path).lower()

        if is_world:
            from ultralytics import YOLOWorld
            model = YOLOWorld(weight_path)
        else:
            model = YOLO(weight_path)

        # ---- 类别过滤 / 设置 ----
        cls_ids: list[int] | None = None
        # YOLO-World 时：display_names 用于落库（原中文），prompt_names 才是给 CLIP 的英文
        display_names: list[str] = list(class_names) if class_names else []
        if is_world and class_names:
            prompt_names, display_names = _to_clip_prompts(class_names)
            print(f"[prelabel] YOLO-World prompts: {prompt_names} (display={display_names})",
                  flush=True)
            # YOLO-World：用 set_classes 注入文本提示
            model.set_classes(prompt_names)
        else:
            names_map = model.names or {}
            name2id = {v: int(k) for k, v in names_map.items()}
            if class_names:
                cls_ids = [name2id[n] for n in class_names if n in name2id]
                if not cls_ids:
                    return {"ok": False,
                            "msg": f"class_names {class_names} 在模型类别 {list(name2id)} 里都找不到。"
                                   f"如果是自定义类，请用 YOLO-World 模型或换为已训练好的检测模型。"}
            elif class_filter:
                cls_ids = list(class_filter)

        names_map = model.names or {}

        imgs = db.query(Image).filter(Image.dataset_id == dataset_id).all()
        total = len(imgs)
        if total == 0:
            return {"ok": False, "msg": "no images"}

        # 删掉旧的 auto_prelabel，避免重复累积
        img_ids = [i.id for i in imgs]
        if img_ids:
            (db.query(Annotation)
               .filter(Annotation.image_id.in_(img_ids),
                       Annotation.source == "auto_prelabel")
               .delete(synchronize_session=False))
            db.commit()

        for img in imgs:
            raw = storage.get_bytes(img.oss_key)
            fd, tmp = tempfile.mkstemp(suffix=".jpg"); os.close(fd)
            with open(tmp, "wb") as f: f.write(raw)

            kwargs = dict(conf=conf, save=False, verbose=False)
            if cls_ids is not None:
                kwargs["classes"] = cls_ids
            res = model.predict(tmp, **kwargs)
            try: os.unlink(tmp)
            except: pass

            boxes = res[0].boxes
            n_boxes = 0 if boxes is None else len(boxes)
            print(f"[prelabel] image {img.id}: {n_boxes} boxes", flush=True)
            if boxes is None or len(boxes) == 0:
                done += 1
                continue
            for xyxy, c, cls in zip(boxes.xyxy.cpu().numpy(),
                                     boxes.conf.cpu().numpy(),
                                     boxes.cls.cpu().numpy().astype(int)):
                x1, y1, x2, y2 = xyxy.tolist()
                w = x2 - x1; h = y2 - y1
                cx = (x1 + x2) / 2; cy = (y1 + y2) / 2
                W, H = img.width or res[0].orig_shape[1], img.height or res[0].orig_shape[0]
                cls_name = (names_map.get(int(cls))
                            or (display_names[int(cls)] if (is_world and display_names
                                                          and int(cls) < len(display_names))
                                else str(int(cls))))
                ann = Annotation(
                    image_id=img.id, type="bbox",
                    class_name=cls_name,
                    data={"cx": cx / W, "cy": cy / H,
                          "w": w / W, "h": h / H,
                          "x1": x1, "y1": y1, "x2": x2, "y2": y2},
                    source="auto_prelabel",
                    confidence=float(c),
                    created_by="ai",
                )
                db.add(ann)

            done += 1
            if done % 10 == 0:
                self.update_state(state="PROGRESS",
                                  meta={"done": done, "total": total})
                db.commit()

        db.add(Event(type="dataset.prelabeled", ref_id=dataset_id,
                     payload={"done": done, "total": total,
                              "model_id": model_id, "model_path": model_path,
                              "class_names": class_names, "is_world": is_world}))
        db.commit()
        return {"ok": True, "done": done, "total": total, "is_world": is_world}
    except Exception as e:
        db.rollback()
        return {"ok": False, "msg": str(e), "done": done}
    finally:
        db.close()
        if tmp_weight and os.path.exists(tmp_weight):
            try: os.unlink(tmp_weight)
            except: pass
