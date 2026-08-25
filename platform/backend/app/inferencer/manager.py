"""管理所有摄像头线程：根据 DB 中 cameras 表 enabled 字段自动启停。

启动时全量同步一次；之后 5 秒轮询一次 DB；
同时订阅 Redis 频道 cv:cam:reload 实现"接口操作即时生效"。
"""
import threading
import time

import redis as redis_lib

from app.core.config import settings
from app.core.db import SessionLocal
from app.models import Camera
from app.inferencer.worker_thread import CameraThread


_redis = redis_lib.from_url(settings.redis_url)


class Manager:
    def __init__(self):
        self.threads: dict[int, CameraThread] = {}
        self.lock = threading.Lock()

    def reconcile(self, only_id: int | None = None):
        """对齐：DB 里 enabled=1 应在跑；enabled=0 应停。"""
        with SessionLocal() as db:
            q = db.query(Camera)
            if only_id is not None:
                q = q.filter(Camera.id == only_id)
            cams = {c.id: c for c in q.all()}

        with self.lock:
            # 启动应跑而未跑的
            for cid, cam in cams.items():
                if cam.enabled and (cid not in self.threads or not self.threads[cid].is_alive()):
                    t = CameraThread(cid)
                    self.threads[cid] = t
                    t.start()
                    print(f"▶️ start cam {cid} {cam.name}")

            # 停止应停而仍在跑的
            ids_to_stop = []
            for cid, t in list(self.threads.items()):
                cam = cams.get(cid)
                should_stop = (cam is None) or (not cam.enabled) or (only_id == cid and cam and not cam.enabled)
                # only_id 模式下只动这一个，不要误停别的
                if only_id is not None and cid != only_id:
                    continue
                if should_stop:
                    ids_to_stop.append(cid)

            for cid in ids_to_stop:
                t = self.threads.pop(cid, None)
                if t:
                    t.stop_event.set()
                    print(f"⏸ stop cam {cid}")

    def loop(self):
        """主循环：周期对齐 + 监听 reload 通知"""
        # 启动一个线程订阅 Redis Pub/Sub
        def _sub():
            ps = _redis.pubsub()
            ps.subscribe("cv:cam:reload")
            for msg in ps.listen():
                if msg.get("type") != "message": continue
                try:
                    cid = int(msg["data"])
                    print(f"📨 reload signal cam {cid}")
                    self.reconcile(only_id=cid)
                except Exception as e:
                    print(f"sub err: {e}")

        threading.Thread(target=_sub, daemon=True).start()

        while True:
            try:
                self.reconcile()
            except Exception as e:
                print(f"reconcile err: {e}")
            time.sleep(5)

