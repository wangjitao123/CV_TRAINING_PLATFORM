"""请求/响应模型集中定义。"""
from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---- Project ----
class ProjectIn(BaseModel):
    name: str
    type: str = "detection"
    description: str = ""

class ProjectOut(ORMBase):
    id: int
    name: str
    type: str
    description: str
    owner: str
    ls_project_id: Optional[int] = None
    created_at: datetime


# ---- Dataset ----
class DatasetIn(BaseModel):
    project_id: int
    name: str
    description: str = ""

class DatasetOut(ORMBase):
    id: int
    project_id: int
    name: str
    description: str
    image_count: int
    train_count: int
    val_count: int
    status: str
    created_at: datetime


# ---- Image ----
class ImageOut(ORMBase):
    id: int
    dataset_id: int
    filename: str
    oss_key: str
    width: int
    height: int
    source: str
    split: str
    created_at: datetime
    url: Optional[str] = None     # 由 service 填
    ann_count: int = 0            # 该图标注总数（含人工 + AI 预标）
    min_conf: Optional[float] = None  # 该图 AI 预标里的最低置信度（难例视图用）


# ---- Annotation ----
class AnnotationOut(ORMBase):
    id: int
    image_id: int
    type: str
    class_name: str
    data: Any
    source: str
    confidence: float
    created_at: datetime


# ---- Train Job ----
class TrainJobIn(BaseModel):
    project_id: int
    dataset_id: int
    base_model: str = "yolov8n.pt"
    epochs: int = 100
    imgsz: int = 640
    batch: int = 16
    extra_hyp: dict = {}

class TrainJobOut(ORMBase):
    id: int
    project_id: int
    dataset_id: Optional[int]
    base_model: str
    hyperparams: Any
    status: str
    progress: float
    celery_task_id: str
    output_model_id: Optional[int]
    error_msg: str
    created_at: datetime


# ---- Camera ----
class CameraIn(BaseModel):
    project_id: Optional[int] = None
    name: str
    rtsp: str
    model_id: Optional[int] = None
    plugin_name: str
    plugin_config: dict = {}
    enabled: int = 0

class CameraOut(ORMBase):
    id: int
    project_id: Optional[int]
    name: str
    rtsp: str
    model_id: Optional[int]
    plugin_name: str
    plugin_config: Any
    enabled: int
    status: str
    last_error: str
    frame_count: int
    last_frame_at: Optional[datetime]
    created_at: datetime
    mjpeg_url: Optional[str] = None


# ---- Distribution Target ----
class TargetIn(BaseModel):
    name: str
    description: str = ""
    base_url: str
    push_path: str = "/api/models/receive"
    auth_type: str = "none"          # none/bearer/api_key/basic
    auth_value: str = ""
    extra_headers: dict = {}
    push_mode: str = "url"           # url / file
    enabled: int = 1

class TargetOut(ORMBase):
    id: int
    name: str
    description: str
    base_url: str
    push_path: str
    auth_type: str
    auth_value: str
    extra_headers: Any
    push_mode: str
    enabled: int
    created_at: datetime


class DistributionOut(ORMBase):
    id: int
    model_id: int
    target_id: int
    status: str
    http_status: Optional[int]
    request_payload: Any
    response_text: str
    error_msg: str
    created_at: datetime


# ---- 通用响应 ----
class Resp(BaseModel):
    code: int = 200
    msg: str = "ok"
    data: Any = None
    total: Optional[int] = None  # 分页总数

