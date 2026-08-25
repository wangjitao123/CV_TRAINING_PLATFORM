"""训练任务：按 project.type 调度不同的训练管线。

支持：
  - detection      → YOLOv8 detect
  - segmentation   → YOLOv8 seg
  - classification → YOLOv8 cls
  - video_action   → 占位（提示用户接入 MMAction2 / VideoMAE）

所有训练完产出权重 → MinIO → 注册到 models 表。
"""
import os
import shutil
import tempfile
from datetime import datetime

from app.tasks.celery_app import celery_app
from app.tasks.exporters import export_dataset
from app.core.db import SessionLocal
from app.core.storage import storage
from app.models import TrainJob, ModelEntry, Event, Project


# 各任务类型的默认基础模型 + 训练 arch 标签
DEFAULT_BASE_MODEL = {
    "detection":      "yolov8n.pt",
    "segmentation":   "yolov8n-seg.pt",
    "classification": "yolov8n-cls.pt",
    "video_action":   "",
}
ARCH_BY_TASK = {
    "detection": "yolov8n", "segmentation": "yolov8n-seg",
    "classification": "yolov8n-cls", "video_action": "video_action_placeholder",
}


def _train_yolo(task_type, job, work_dir, classes, data_target):
    """detection / segmentation / classification 都走这条线。
    YOLO('xxx.pt').train() 会根据权重自动判断是 detect/seg/classify。
    """
    from app.core.torch_compat import patch_torch_load_for_ultralytics
    patch_torch_load_for_ultralytics()
    from ultralytics import YOLO

    hp = job.hyperparams or {}
    base = job.base_model or DEFAULT_BASE_MODEL[task_type]
    model = YOLO(base)

    train_kwargs = dict(
        data=data_target,
        epochs=hp.get("epochs", 100),
        imgsz=hp.get("imgsz", 640 if task_type != "classification" else 224),
        batch=hp.get("batch", 16),
        project=os.path.join(work_dir, "runs"),
        name=f"job_{job.id}",
        exist_ok=True,
        verbose=False,
    )

    # ============================================================
    # 进度回调：每个 epoch 结束写一次 job.progress + 打印日志
    # ultralytics 支持 model.add_callback("on_train_epoch_end", fn)
    # ============================================================
    job_id = job.id  # 闭包里只用 id，避免跨 session 引用 ORM 对象
    total_epochs_holder = {"n": train_kwargs.get("epochs", 100)}

    def _on_epoch_end(trainer):
        try:
            cur = int(getattr(trainer, "epoch", 0)) + 1  # 0-based → 1-based
            total = int(getattr(trainer, "epochs", total_epochs_holder["n"])) or total_epochs_holder["n"]
            ratio = max(0.0, min(0.99, cur / float(total)))
            # 单独开 session 写库，不污染外层事务
            _db = SessionLocal()
            try:
                _j = _db.get(TrainJob, job_id)
                if _j:
                    _j.progress = ratio
                    _db.commit()
            finally:
                _db.close()
            # 打印一行到 worker 日志，方便 docker logs 看
            metrics = getattr(trainer, "metrics", {}) or {}
            print(f"[train job={job_id}] epoch {cur}/{total} "
                  f"({ratio*100:.1f}%) metrics={metrics}", flush=True)
        except Exception as e:
            print(f"[train job={job_id}] progress callback error: {e}", flush=True)

    model.add_callback("on_train_epoch_end", _on_epoch_end)

    # ============================================================
    # 【临时】小目标检测调优配方（参考外部 train.py 脚本，默认生效）
    # 仅对 detection 任务覆盖，想还原成默认值删除下面整段 if 即可。
    # ⚠️ 用户可通过前端「高级超参」/ extra_hyp 覆盖下方任意默认值：
    #    超参优先级：用户配置(extra_hyp) > 自动配方默认值
    # ⚠️ 自动判断 GPU/CPU：
    #    GPU → 激进配方（imgsz=1280, batch=4, cache=ram, copy_paste=0.5）
    #    CPU → 安全配方（imgsz=640,  batch=4, cache=False, 关掉重型增强）
    #    否则 CPU + 1280 极易 OOM 且训练慢到不可用（单 batch >60s）。
    # ============================================================
    if task_type == "detection":
        try:
            import torch
            has_gpu = torch.cuda.is_available()
        except Exception:
            has_gpu = False

        # 用户传入的优化器/设备，透传给 ultralytics（留空则用默认）
        if hp.get("optimizer"):
            train_kwargs["optimizer"] = hp["optimizer"]
        if hp.get("device") not in (None, ""):
            train_kwargs["device"] = hp["device"]

        common = dict(
            lr0=hp.get("lr0", 0.0006),
            lrf=hp.get("lrf", 0.01),
            nbs=hp.get("nbs", 64),
            patience=hp.get("patience", 10),
            save_period=hp.get("save_period", 5),
            mosaic=hp.get("mosaic", 0.8),
            close_mosaic=hp.get("close_mosaic", 15),
            hsv_h=hp.get("hsv_h", 0.015),
            hsv_s=hp.get("hsv_s", 0.7),
            hsv_v=hp.get("hsv_v", 0.4),
            degrees=hp.get("degrees", 0.0),
            perspective=hp.get("perspective", 0.0),
            scale=hp.get("scale", 0.3),
            fliplr=hp.get("fliplr", 0.5),
            overlap_mask=hp.get("overlap_mask", False),
            mask_ratio=hp.get("mask_ratio", 4),
            single_cls=hp.get("single_cls", False),
            val=hp.get("val", True),
            save=hp.get("save", True),
        )
        if has_gpu:
            train_kwargs.update(common)
            train_kwargs.update(dict(
                imgsz=hp.get("imgsz", 1280),
                epochs=hp.get("epochs", 60),
                batch=hp.get("batch", 4),
                cache=hp.get("cache", "ram"),
                copy_paste=hp.get("copy_paste", 0.5),
            ))
            print(f"[train job={job_id}] using GPU recipe: imgsz={train_kwargs['imgsz']} "
                  f"batch={train_kwargs['batch']} cache={train_kwargs['cache']}",
                  flush=True)
        else:
            train_kwargs.update(common)
            train_kwargs.update(dict(
                imgsz=hp.get("imgsz", 640),     # CPU 上 1280 不可用
                epochs=hp.get("epochs", 30),    # CPU 慢，先少跑
                batch=hp.get("batch", 4),
                cache=hp.get("cache", False),   # 默认关闭 RAM 缓存避免 OOM（用户可显式开启）
                copy_paste=hp.get("copy_paste", 0.0),  # 默认关闭，CPU 上太慢
                amp=hp.get("amp", False),       # CPU 默认不支持 AMP
                workers=hp.get("workers", 0),
            ))
            print(f"[train job={job_id}] ⚠ no GPU detected, using CPU-safe recipe: "
                  f"imgsz={train_kwargs['imgsz']} batch={train_kwargs['batch']} "
                  f"cache={train_kwargs['cache']}",
                  flush=True)

    model.train(**train_kwargs)

    sub = "classify" if task_type == "classification" else (
          "segment" if task_type == "segmentation" else "detect")
    candidates = [
        os.path.join(work_dir, "runs", f"job_{job.id}", "weights", "best.pt"),
        os.path.join(work_dir, "runs", sub, f"job_{job.id}", "weights", "best.pt"),
    ]
    best = next((p for p in candidates if os.path.exists(p)), None)
    if not best:
        raise RuntimeError("训练完没找到 best.pt，请查看 worker 日志")
    return best


def _train_video_action(task_type, job, work_dir, classes, data_target):
    """视频行为识别 —— 当前是占位实现。

    完整方案需要：
      pip install mmaction2 / decord   或  pip install transformers (VideoMAE)
    然后用 train.csv 跑 SlowFast / VideoMAE 微调。
    本平台先抛错，提示用户切到外部脚本训练后再用「导入模型」上传权重。
    """
    raise NotImplementedError(
        "video_action 训练管线尚未集成。建议：\n"
        "  1. 用本平台导出的 train.csv / val.csv 跑 MMAction2 / VideoMAE\n"
        "  2. 训完用「模型库 → 导入模型」上传权重，task_type 选 video_action\n"
        f"  导出目录（仅日志）：{work_dir}"
    )


@celery_app.task(bind=True, name="train_model")
def train_model(self, train_job_id: int) -> dict:
    db = SessionLocal()
    work_dir = tempfile.mkdtemp(prefix=f"train_{train_job_id}_")
    try:
        job = db.get(TrainJob, train_job_id)
        if not job:
            return {"ok": False, "msg": "job not found"}

        proj = db.get(Project, job.project_id)
        task_type = (proj.type if proj else "detection") or "detection"

        job.status = "running"; job.started_at = datetime.utcnow()
        job.celery_task_id = self.request.id
        db.commit()

        # 1. 导出数据集（按任务类型生成不同格式）
        self.update_state(state="PROGRESS",
                          meta={"stage": "exporting", "task_type": task_type})
        data_target, classes = export_dataset(task_type, db, job.dataset_id, work_dir)
        if not classes:
            raise RuntimeError("数据集里还没有有效标注")

        # 2. 训练
        self.update_state(state="PROGRESS",
                          meta={"stage": "training", "classes": classes, "task_type": task_type})
        if task_type == "video_action":
            best = _train_video_action(task_type, job, work_dir, classes, data_target)
        else:
            best = _train_yolo(task_type, job, work_dir, classes, data_target)

        # 3. 上传权重 + 注册模型
        self.update_state(state="PROGRESS", meta={"stage": "uploading"})
        with open(best, "rb") as f:
            weight_bytes = f.read()
        weight_key = f"models/job{train_job_id}/best.pt"
        storage.put_bytes(weight_key, weight_bytes, "application/octet-stream")

        m = ModelEntry(
            project_id=job.project_id,
            name=f"trained_job{train_job_id}",
            version=f"v{train_job_id}",
            framework="ultralytics",
            arch=ARCH_BY_TASK.get(task_type, "unknown"),
            task_type=task_type,
            weight_oss_key=weight_key,
            metrics={"classes": classes, "task_type": task_type},
            parent_train_job_id=train_job_id,
            status="published",
        )
        db.add(m); db.flush()
        job.output_model_id = m.id
        job.status = "done"; job.progress = 1.0
        job.finished_at = datetime.utcnow()
        db.add(Event(type="train.done", ref_id=train_job_id,
                     payload={"model_id": m.id, "task_type": task_type, "classes": classes}))
        db.commit()
        return {"ok": True, "model_id": m.id, "task_type": task_type}

    except Exception as e:
        db.rollback()
        job = db.get(TrainJob, train_job_id)
        if job:
            job.status = "failed"
            job.error_msg = str(e)[:1000]
            job.finished_at = datetime.utcnow()
            db.commit()
        return {"ok": False, "msg": str(e)}
    finally:
        db.close()
        shutil.rmtree(work_dir, ignore_errors=True)

