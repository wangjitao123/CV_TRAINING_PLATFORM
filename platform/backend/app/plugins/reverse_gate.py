"""逆行检测插件（移植自 legacy/reverse_gate_multi.py 的 _render_and_judge）。

配置：
  gate_line: [[x1,y1],[x2,y2]]
  reverse_dir: up/down/left/right
  alert_cooldown: 同 ID 报警冷却秒数
  track_history_len: 每个 ID 保留多少帧轨迹
"""
import time
from collections import defaultdict, deque

import cv2

from app.plugins.base import BasePlugin, Alert


def _ccw(A, B, C):
    return (C[1]-A[1])*(B[0]-A[0]) > (B[1]-A[1])*(C[0]-A[0])

def _segments_intersect(p1, p2, p3, p4):
    return (_ccw(p1,p3,p4) != _ccw(p2,p3,p4)) and \
           (_ccw(p1,p2,p3) != _ccw(p1,p2,p4))

def _is_reverse(prev, curr, direction):
    dx, dy = curr[0]-prev[0], curr[1]-prev[1]
    return {"up": dy<0, "down": dy>0,
            "left": dx<0, "right": dx>0}.get(direction, False)


class ReverseGatePlugin(BasePlugin):
    name = "reverse_gate"
    description = "防尘门 / 通道人员逆行检测（基于跨线 + 方向判定）"
    requires_tracking = True
    config_schema = {
        "fields": [
            {"key": "gate_line", "type": "line", "label": "门线 (画面上 2 点)",
             "default": [[200, 400], [1080, 400]]},
            {"key": "reverse_dir", "type": "select",
             "options": ["up", "down", "left", "right"],
             "default": "up", "label": "逆行方向"},
            {"key": "alert_cooldown", "type": "number", "default": 10, "label": "报警冷却秒"},
            {"key": "track_history_len", "type": "number", "default": 30, "label": "轨迹长度"},
            {"key": "infer_interval", "type": "number", "default": 3, 
             "label": "跳帧间隔 (每N帧推理一次，值越大性能越好但可能漏检)"},
        ]
    }

    def on_start(self):
        cfg = self.config
        gl = cfg.get("gate_line", [[200, 400], [1080, 400]])
        self.gate = [tuple(gl[0]), tuple(gl[1])]
        self.rev_dir = cfg.get("reverse_dir", "up")
        self.cooldown = cfg.get("alert_cooldown", 10)
        self.track_history = defaultdict(
            lambda: deque(maxlen=cfg.get("track_history_len", 30)))
        self.alerted_ids = {}

    def process(self, frame, results):
        annotated = frame.copy()

        # 画门线
        cv2.line(annotated, self.gate[0], self.gate[1], (0, 255, 255), 2)
        cv2.putText(annotated,
                    f"GATE rev={self.rev_dir} cam={self.ctx.get('camera_name','')}",
                    (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)

        boxes = results[0].boxes if results else None
        if boxes is None or boxes.id is None:
            return annotated

        now = time.time()
        ids = boxes.id.cpu().numpy().astype(int)
        xyxys = boxes.xyxy.cpu().numpy()
        confs = boxes.conf.cpu().numpy()

        for tid, xyxy, conf in zip(ids, xyxys, confs):
            x1, y1, x2, y2 = xyxy.astype(int)
            foot = ((x1+x2)//2, y2)
            self.track_history[tid].append(foot)

            cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 255, 0), 2)
            cv2.putText(annotated, f"ID{tid}", (x1, y1-6),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)
            pts = list(self.track_history[tid])
            for i in range(1, len(pts)):
                cv2.line(annotated, pts[i-1], pts[i], (255, 128, 0), 2)

            if len(self.track_history[tid]) < 2:
                continue
            prev, curr = self.track_history[tid][-2], self.track_history[tid][-1]
            if not _segments_intersect(prev, curr, self.gate[0], self.gate[1]):
                continue
            if not _is_reverse(prev, curr, self.rev_dir):
                continue
            if tid in self.alerted_ids and now - self.alerted_ids[tid] < self.cooldown:
                continue
            self.alerted_ids[tid] = now

            cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 0, 255), 3)
            cv2.putText(annotated, f"REVERSE ID{tid}", (x1, y1-20),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

            self.ctx["emit_alert"](
                Alert(obj_type="逆行出门", conf=float(conf), level="warn",
                      message=f"ID {int(tid)} 越线逆行",
                      bbox=[int(x1), int(y1), int(x2), int(y2)],
                      extra={"track_id": int(tid)}),
                annotated,
            )
        return annotated

