"""单路摄像头工作线程：RTSP / 视频文件 → 模型 → 插件 → 报警/推流。"""
import os
import tempfile
import threading
import time
from datetime import datetime

import cv2
import redis as redis_lib

from app.core.config import settings
from app.core.db import SessionLocal
from app.core.storage import storage
from app.models import Camera, ModelEntry, InferenceRecord, Event, InferenceSession
from app.plugins import get_plugin


_redis = redis_lib.from_url(settings.redis_url)


class CameraThread(threading.Thread):
    """每路摄像头一个线程；外部通过 .stop_event 停止。"""

    def __init__(self, camera_id: int):
        super().__init__(daemon=True, name=f"cam-{camera_id}")
        self.camera_id = camera_id
        self.stop_event = threading.Event()

    # ---------- 工具 ----------
    def _set_status(self, status: str, err: str = ""):
        with SessionLocal() as db:
            cam = db.get(Camera, self.camera_id)
            if cam:
                cam.status = status
                if err: cam.last_error = err[:1000]
                db.commit()

    def _emit_alert(self, alert, screenshot_bgr):
        """把插件抛出的 Alert 落盘 + 写库 + 写事件 + 更新 session 计数"""
        try:
            ts = int(time.time() * 1000)
            ok, jpg = cv2.imencode(".jpg", screenshot_bgr,
                                    [cv2.IMWRITE_JPEG_QUALITY, 85])
            if not ok: return
            key = f"alerts/cam{self.camera_id}/{ts}_{alert['obj_type']}.jpg"
            storage.put_bytes(key, jpg.tobytes(), "image/jpeg")
            url = storage.presigned_get(key, expires_seconds=7 * 86400)

            with SessionLocal() as db:
                rec = InferenceRecord(
                    model_id=self.model_id,
                    source_type="rtsp",
                    source_ref=str(self.camera_id),
                    result=alert,
                    score=alert["conf"],
                    alert_level=alert["level"],
                    screenshot_oss_key=key,
                    camera_id=str(self.camera_id),
                )
                db.add(rec)
                db.add(Event(type="inference.alert",
                             ref_id=self.camera_id,
                             payload={"alert": dict(alert), "url": url}))
                if self.session_id:
                    s = db.get(InferenceSession, self.session_id)
                    if s: s.alert_count = (s.alert_count or 0) + 1
                db.commit()
        except Exception as e:
            print(f"[cam {self.camera_id}] emit_alert err: {e}")

    # ---------- 主循环 ----------
    def run(self):
        print(f"🚀 [cam {self.camera_id}] thread start")
        try:
            self._set_status("connecting")
            cfg = self._load_config()
            if not cfg: return

            # 加载模型
            from app.core.torch_compat import patch_torch_load_for_ultralytics
            patch_torch_load_for_ultralytics()
            from ultralytics import YOLO
            weight = self._fetch_weight(cfg["weight_oss_key"])
            model = YOLO(weight) if weight else YOLO("yolov8n.pt")

            # 实例化插件
            PluginCls = get_plugin(cfg["plugin_name"])
            if not PluginCls:
                self._set_status("error", f"plugin {cfg['plugin_name']} 未注册")
                return
            plugin = PluginCls(
                config=cfg["plugin_config"] or {},
                ctx={
                    "camera_id": self.camera_id,
                    "camera_name": cfg["name"],
                    "frame_w": 1280, "frame_h": 720,
                    "emit_alert": self._emit_alert,
                },
            )
            plugin.on_start()
            self.model_id = cfg["model_id"]

            # 建一个 InferenceSession
            with SessionLocal() as db:
                s = InferenceSession(camera_id=self.camera_id)
                db.add(s); db.commit(); db.refresh(s)
                self.session_id = s.id

            # 连接 RTSP 或打开视频文件
            source = cfg.get("source", cfg["rtsp"])
            is_video_file = source.endswith(('.mp4', '.avi', '.mov', '.mkv', '.flv', '.wmv'))
            
            cap = cv2.VideoCapture(source)
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            
            if not cap.isOpened():
                self._set_status("error", f"无法打开视频源: {source}")
                return
            
            self._set_status("running")
            
            # 如果是视频文件，获取总帧数和 FPS
            total_frames = 0
            fps = 30
            if is_video_file:
                total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
                fps = cap.get(cv2.CAP_PROP_FPS) or 30
                print(f"📹 [cam {self.camera_id}] 视频文件: {source}, 总帧数: {total_frames}, FPS: {fps}")

            # 主循环
            frame_n = 0
            last_infer_time = 0
            # 从插件配置中读取跳帧间隔，默认每 3 帧推理一次
            infer_interval = cfg.get("plugin_config", {}).get("infer_interval", 3)
            if infer_interval < 1:
                infer_interval = 1
            print(f"⚙️ [cam {self.camera_id}] 跳帧间隔: {infer_interval} (每 {infer_interval} 帧推理一次)")
            
            while not self.stop_event.is_set():
                ret, frame = cap.read()
                if not ret:
                    if is_video_file:
                        # 视频文件播放完毕，重新开始
                        print(f"🔄 [cam {self.camera_id}] 视频播放完毕，重新从头开始")
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        continue
                    else:
                        # RTSP 流断开，尝试重连
                        time.sleep(0.5)
                        if not cap.isOpened():
                            cap = cv2.VideoCapture(source)
                        continue

                frame_n += 1
                
                # 跳帧策略：只对部分帧进行推理
                should_infer = (frame_n % infer_interval == 0)
                
                if should_infer:
                    # 推理 / 跟踪
                    if PluginCls.requires_tracking:
                        results = model.track(frame, persist=True, conf=0.4,
                                               tracker="bytetrack.yaml", verbose=False)
                    else:
                        results = model.predict(frame, conf=0.4, verbose=False)

                    annotated = plugin.process(frame, results)
                    
                    # 写最新帧到 Redis 供 MJPEG 拉
                    ok, jpg = cv2.imencode(".jpg", annotated,
                                            [cv2.IMWRITE_JPEG_QUALITY, 60])  # 降低 JPEG 质量提升性能
                    if ok:
                        _redis.set(f"cv:cam:{self.camera_id}:frame",
                                    jpg.tobytes(), ex=10)
                else:
                    # 不推理的帧，直接使用原图（或上一帧的标注结果）
                    # 为了性能，这里跳过，Web 端会显示上一帧
                    pass

                # 定期更新统计信息
                if frame_n % 50 == 0:
                    with SessionLocal() as db:
                        cam = db.get(Camera, self.camera_id)
                        if cam:
                            cam.frame_count = frame_n
                            cam.last_frame_at = datetime.utcnow()
                            db.commit()
                    
                    if is_video_file and total_frames > 0:
                        progress = (frame_n / total_frames) * 100
                        if frame_n % 100 == 0:
                            elapsed = time.time() - last_infer_time if last_infer_time > 0 else 0
                            fps_actual = 50 / elapsed if elapsed > 0 else 0
                            print(f"📊 [cam {self.camera_id}] 视频进度: {progress:.1f}% ({frame_n}/{total_frames}), 实际FPS: {fps_actual:.1f}")
                            last_infer_time = time.time()

            plugin.on_stop()
            cap.release()
        except Exception as e:
            import traceback; traceback.print_exc()
            self._set_status("error", str(e))
        finally:
            self._set_status("stopped")
            with SessionLocal() as db:
                if getattr(self, "session_id", None):
                    s = db.get(InferenceSession, self.session_id)
                    if s:
                        s.stopped_at = datetime.utcnow()
                        s.frame_count = getattr(self, "frame_n", 0)
                        db.commit()
            print(f"🛑 [cam {self.camera_id}] stopped")

    # ---------- helpers ----------
    def _load_config(self):
        with SessionLocal() as db:
            cam = db.get(Camera, self.camera_id)
            if not cam: return None
            weight_key = ""
            if cam.model_id:
                m = db.get(ModelEntry, cam.model_id)
                if m: weight_key = m.weight_oss_key
            
            # 判断是 RTSP 还是视频文件
            source = cam.rtsp
            # 如果 rtsp 字段包含视频文件路径标记，则作为视频处理
            # 支持格式: file:///path/to/video.mp4 或直接 /path/to/video.mp4
            if source.startswith("file://"):
                source = source[7:]  # 去掉 file:// 前缀
            
            return {
                "name": cam.name, 
                "rtsp": cam.rtsp,
                "source": source,  # 新增：实际的视频源（可能是文件路径）
                "model_id": cam.model_id, 
                "weight_oss_key": weight_key,
                "plugin_name": cam.plugin_name,
                "plugin_config": cam.plugin_config,
            }

    def _fetch_weight(self, oss_key: str) -> str | None:
        if not oss_key: return None
        fd, p = tempfile.mkstemp(suffix=".pt"); os.close(fd)
        with open(p, "wb") as f:
            f.write(storage.get_bytes(oss_key))
        return p

