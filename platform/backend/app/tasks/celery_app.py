from celery import Celery
from app.core.config import settings

celery_app = Celery(
    "cv_platform",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "app.tasks.extract_frames_task",
        "app.tasks.prelabel_task",
        "app.tasks.train_task",
        "app.tasks.augment_task",
    ],
)

celery_app.conf.update(
    task_track_started=True,
    task_time_limit=60 * 60 * 8,        # 训练任务最多 8h
    worker_max_tasks_per_child=20,
    timezone="Asia/Shanghai",
    enable_utc=False,
)

