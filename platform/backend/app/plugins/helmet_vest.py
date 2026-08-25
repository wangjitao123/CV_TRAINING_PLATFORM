"""安全帽/反光衣 低置信度违规报警插件（移植自 legacy/video4.py）。

工作模型：当模型识别出某类目标 (如 0=未戴安全帽, 1=未穿反光衣) 但置信度低于阈值时
报警一次（冷却时间内不重复）。
"""
import time
import cv2

from app.plugins.base import BasePlugin, Alert


class HelmetVestPlugin(BasePlugin):
    name = "helmet_vest_low_conf"
    description = "安全帽 / 反光衣 低置信度违规报警"
    requires_tracking = False
    config_schema = {
        "fields": [
            {"key": "class_map", "type": "json", "label": "类别映射 cls_id→中文",
             "default": {"0": "未戴安全帽", "1": "未穿反光衣"}},
            {"key": "low_conf_threshold", "type": "number", "default": 0.6, "label": "低置信度阈值"},
            {"key": "alert_cooldown", "type": "number", "default": 10, "label": "报警冷却秒"},
        ]
    }

    def on_start(self):
        self.class_map = {int(k): v for k, v in self.config.get("class_map", {}).items()}
        self.thr = self.config.get("low_conf_threshold", 0.6)
        self.cooldown = self.config.get("alert_cooldown", 10)
        self.last_alert = {}

    def process(self, frame, results):
        annotated = results[0].plot() if results else frame.copy()
        boxes = results[0].boxes if results else None
        if boxes is None: return annotated

        now = time.time()
        for box in boxes:
            cls_id = int(box.cls[0])
            conf = float(box.conf[0])
            obj_type = self.class_map.get(cls_id)
            if not obj_type: continue
            if conf >= self.thr: continue
            if obj_type in self.last_alert and now - self.last_alert[obj_type] < self.cooldown:
                continue
            self.last_alert[obj_type] = now

            x1, y1, x2, y2 = box.xyxy.cpu().numpy()[0].astype(int)
            cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 0, 255), 2)
            cv2.putText(annotated, f"{obj_type} {conf:.2f}",
                        (x1, y1-10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1)

            self.ctx["emit_alert"](
                Alert(obj_type=obj_type, conf=conf, level="warn",
                      message=f"低置信度 {obj_type} {conf:.2f}",
                      bbox=[int(x1), int(y1), int(x2), int(y2)]),
                annotated,
            )
        return annotated

