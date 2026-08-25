"""所有 ORM 模型集中在此（Phase 0 简化）。线上可拆分。"""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Text, DateTime, ForeignKey, Float, JSON, Index
)
from sqlalchemy.orm import relationship

from app.core.db import Base


# ---------- 项目 ----------
class Project(Base):
    __tablename__ = "projects"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(128), nullable=False, unique=True)
    type = Column(String(32), default="detection")  # detection/classification/video_action
    description = Column(Text, default="")
    owner = Column(String(64), default="anonymous")
    ls_project_id = Column(Integer, nullable=True)   # 对应 Label Studio 里的 project id
    created_at = Column(DateTime, default=datetime.utcnow)

    datasets = relationship("Dataset", back_populates="project", cascade="all, delete-orphan")
    models = relationship("ModelEntry", back_populates="project")


# ---------- 数据集 ----------
class Dataset(Base):
    __tablename__ = "datasets"
    id = Column(Integer, primary_key=True, autoincrement=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(128), nullable=False)
    description = Column(Text, default="")
    image_count = Column(Integer, default=0)
    train_count = Column(Integer, default=0)
    val_count = Column(Integer, default=0)
    status = Column(String(32), default="ready")
    created_at = Column(DateTime, default=datetime.utcnow)

    project = relationship("Project", back_populates="datasets")
    images = relationship("Image", back_populates="dataset", cascade="all, delete-orphan")


# ---------- 图像 ----------
class Image(Base):
    __tablename__ = "images"
    id = Column(Integer, primary_key=True, autoincrement=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False)
    filename = Column(String(255), nullable=False)
    oss_key = Column(String(512), nullable=False)
    width = Column(Integer, default=0)
    height = Column(Integer, default=0)
    sha256 = Column(String(64), default="")
    source = Column(String(32), default="upload")  # upload/video_extract/imported
    split = Column(String(16), default="none")     # train/val/none
    meta = Column(JSON, default=dict)
    ls_task_id = Column(Integer, nullable=True)    # 对应 LS 里的 task id
    created_at = Column(DateTime, default=datetime.utcnow)

    dataset = relationship("Dataset", back_populates="images")
    annotations = relationship("Annotation", back_populates="image", cascade="all, delete-orphan")

Index("idx_image_dataset", Image.dataset_id)


# ---------- 标注 ----------
class Annotation(Base):
    __tablename__ = "annotations"
    id = Column(Integer, primary_key=True, autoincrement=True)
    image_id = Column(Integer, ForeignKey("images.id", ondelete="CASCADE"), nullable=False)
    type = Column(String(32), default="bbox")  # bbox/polygon/classification/keypoint
    class_name = Column(String(64), nullable=False)
    data = Column(JSON, nullable=False)        # 形如 {x,y,w,h} (yolo归一化) 或 polygon points
    source = Column(String(32), default="manual")  # manual/auto_prelabel/imported
    confidence = Column(Float, default=1.0)
    created_by = Column(String(64), default="anonymous")
    created_at = Column(DateTime, default=datetime.utcnow)

    image = relationship("Image", back_populates="annotations")


# ---------- 模型注册表 ----------
class ModelEntry(Base):
    __tablename__ = "models"
    id = Column(Integer, primary_key=True, autoincrement=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    name = Column(String(128), nullable=False)
    version = Column(String(32), default="v1")
    framework = Column(String(32), default="ultralytics")
    arch = Column(String(64), default="yolov8n")
    task_type = Column(String(32), default="detection")
    weight_oss_key = Column(String(512), default="")
    metrics = Column(JSON, default=dict)
    parent_train_job_id = Column(Integer, nullable=True)
    status = Column(String(16), default="draft")  # draft/published/archived
    created_at = Column(DateTime, default=datetime.utcnow)

    project = relationship("Project", back_populates="models")


# ---------- 训练任务 ----------
class TrainJob(Base):
    __tablename__ = "train_jobs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    dataset_id = Column(Integer, ForeignKey("datasets.id", ondelete="SET NULL"), nullable=True)
    base_model = Column(String(128), default="yolov8n.pt")
    hyperparams = Column(JSON, default=dict)
    status = Column(String(16), default="pending")   # pending/running/done/failed/cancelled
    progress = Column(Float, default=0.0)
    celery_task_id = Column(String(64), default="")
    log_oss_key = Column(String(512), default="")
    output_model_id = Column(Integer, nullable=True)
    error_msg = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)


# ---------- 推断记录 ----------
class InferenceRecord(Base):
    __tablename__ = "inference_records"
    id = Column(Integer, primary_key=True, autoincrement=True)
    model_id = Column(Integer, ForeignKey("models.id", ondelete="SET NULL"), nullable=True)
    source_type = Column(String(32), default="image")  # image/video_frame/rtsp
    source_ref = Column(String(512), default="")      # url 或 camera_id
    result = Column(JSON, default=dict)
    score = Column(Float, default=0.0)
    alert_level = Column(String(16), default="info")  # info/warn/critical
    screenshot_oss_key = Column(String(512), default="")
    camera_id = Column(String(64), default="")
    created_at = Column(DateTime, default=datetime.utcnow)

Index("idx_inf_time", InferenceRecord.created_at)
Index("idx_inf_cam", InferenceRecord.camera_id)


# ---------- 事件流 ----------
class Event(Base):
    __tablename__ = "events"
    id = Column(Integer, primary_key=True, autoincrement=True)
    type = Column(String(64), nullable=False)   # train.progress / inference.alert / dataset.updated
    ref_id = Column(Integer, nullable=True)
    payload = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow)


# ---------- 摄像头（业务实例的载体） ----------
class Camera(Base):
    __tablename__ = "cameras"
    id = Column(Integer, primary_key=True, autoincrement=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    name = Column(String(128), nullable=False)
    rtsp = Column(String(512), nullable=False)
    model_id = Column(Integer, ForeignKey("models.id", ondelete="SET NULL"), nullable=True)
    plugin_name = Column(String(64), nullable=False)
    plugin_config = Column(JSON, default=dict)
    enabled = Column(Integer, default=0)              # 0/1
    status = Column(String(32), default="stopped")    # stopped/connecting/running/error
    last_error = Column(Text, default="")
    frame_count = Column(Integer, default=0)
    last_frame_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


# ---------- 推断会话（运行时统计） ----------
class InferenceSession(Base):
    __tablename__ = "inference_sessions"
    id = Column(Integer, primary_key=True, autoincrement=True)
    camera_id = Column(Integer, ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False)
    started_at = Column(DateTime, default=datetime.utcnow)
    stopped_at = Column(DateTime, nullable=True)
    alert_count = Column(Integer, default=0)
    frame_count = Column(Integer, default=0)
    note = Column(Text, default="")


# ---------- 模型下发目标（下游推理平台） ----------
class DistributionTarget(Base):
    __tablename__ = "distribution_targets"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(128), nullable=False, unique=True)
    description = Column(Text, default="")
    base_url = Column(String(512), nullable=False)         # 下游平台 base url
    push_path = Column(String(255), default="/api/models/receive")  # 接收接口路径
    auth_type = Column(String(16), default="none")         # none / bearer / api_key / basic
    auth_value = Column(String(512), default="")           # token / api key / 'user:pwd'
    extra_headers = Column(JSON, default=dict)             # 任意自定义头
    push_mode = Column(String(16), default="url")          # url=只发下载URL  /  file=POST 整个权重文件
    enabled = Column(Integer, default=1)
    created_at = Column(DateTime, default=datetime.utcnow)


# ---------- 下发记录 ----------
class Distribution(Base):
    __tablename__ = "distributions"
    id = Column(Integer, primary_key=True, autoincrement=True)
    model_id = Column(Integer, ForeignKey("models.id", ondelete="CASCADE"), nullable=False)
    target_id = Column(Integer, ForeignKey("distribution_targets.id", ondelete="CASCADE"), nullable=False)
    status = Column(String(16), default="pending")       # pending/success/failed
    http_status = Column(Integer, nullable=True)
    request_payload = Column(JSON, default=dict)
    response_text = Column(Text, default="")
    error_msg = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)


# ---------- 视频片段（行为识别专用） ----------
class VideoClip(Base):
    __tablename__ = "video_clips"
    id = Column(Integer, primary_key=True, autoincrement=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False)
    video_oss_key = Column(String(512), nullable=False)
    filename = Column(String(255), default="")
    start_sec = Column(Float, default=0.0)
    end_sec = Column(Float, default=0.0)
    label = Column(String(64), default="")
    fps = Column(Float, default=0.0)
    width = Column(Integer, default=0)
    height = Column(Integer, default=0)
    split = Column(String(16), default="none")
    source = Column(String(32), default="manual")
    created_at = Column(DateTime, default=datetime.utcnow)

Index("idx_clip_dataset", VideoClip.dataset_id)

