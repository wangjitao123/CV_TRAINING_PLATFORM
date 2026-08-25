"""
快速检查摄像头状态和报警记录的工具脚本
"""
import sys
import os
from pathlib import Path
from datetime import datetime, timedelta

# 添加 backend 目录到 Python 路径
backend_dir = Path(__file__).parent
sys.path.insert(0, str(backend_dir))

# 加载 .env 文件
env_file = backend_dir.parent / ".env"
if env_file.exists():
    with open(env_file, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                key, value = line.split('=', 1)
                key = key.strip()
                value = value.strip()
                if value.startswith(('"', "'")) and value.endswith(('"', "'")):
                    value = value[1:-1]
                if '#' in value:
                    value = value.split('#')[0].strip()
                os.environ[key] = value

from app.core.db import SessionLocal
from app.models import Camera, InferenceRecord, Event, InferenceSession


def check_cameras():
    """检查所有摄像头状态"""
    print("\n" + "="*60)
    print("📹 摄像头状态")
    print("="*60)
    
    with SessionLocal() as db:
        cameras = db.query(Camera).all()
        
        if not cameras:
            print("❌ 还没有摄像头，请先运行 add_video_camera.py 添加视频")
            return []
        
        for cam in cameras:
            status_icon = {
                "running": "✅",
                "stopped": "⏸️ ",
                "connecting": "🔄",
                "error": "❌"
            }.get(cam.status, "❓")
            
            enabled_icon = "🟢" if cam.enabled else "⚪"
            
            print(f"\n{status_icon} [{cam.id}] {enabled_icon} {cam.name}")
            print(f"   状态: {cam.status}")
            print(f"   视频源: {cam.rtsp}")
            print(f"   插件: {cam.plugin_name}")
            print(f"   帧数: {cam.frame_count or 0}")
            if cam.last_frame_at:
                print(f"   最后更新: {cam.last_frame_at}")
            if cam.last_error:
                print(f"   错误: {cam.last_error[:100]}")
            
            # 显示插件配置
            if cam.plugin_config:
                print(f"   配置:")
                for key, value in cam.plugin_config.items():
                    print(f"     - {key}: {value}")
        
        return cameras


def check_recent_alerts(minutes=30):
    """检查最近的报警"""
    print("\n" + "="*60)
    print(f"🚨 最近 {minutes} 分钟的报警")
    print("="*60)
    
    with SessionLocal() as db:
        since = datetime.utcnow() - timedelta(minutes=minutes)
        alerts = db.query(InferenceRecord).filter(
            InferenceRecord.created_at >= since,
            InferenceRecord.alert_level == 'warn'
        ).order_by(InferenceRecord.created_at.desc()).limit(20).all()
        
        if not alerts:
            print("✅ 没有报警记录")
            return
        
        for alert in alerts:
            print(f"\n⚠️  时间: {alert.created_at}")
            print(f"   类型: {alert.result.get('obj_type', 'N/A')}")
            print(f"   置信度: {alert.score:.2f}")
            print(f"   消息: {alert.result.get('message', 'N/A')}")
            if alert.screenshot_oss_key:
                print(f"   截图: {alert.screenshot_oss_key}")


def check_sessions():
    """检查推理会话"""
    print("\n" + "="*60)
    print("📊 推理会话统计")
    print("="*60)
    
    with SessionLocal() as db:
        sessions = db.query(InferenceSession).order_by(
            InferenceSession.started_at.desc()
        ).limit(10).all()
        
        if not sessions:
            print("📭 没有会话记录")
            return
        
        for session in sessions:
            duration = ""
            if session.stopped_at:
                delta = session.stopped_at - session.started_at
                duration = f"持续 {delta.total_seconds()/60:.1f} 分钟"
            else:
                delta = datetime.utcnow() - session.started_at
                duration = f"已运行 {delta.total_seconds()/60:.1f} 分钟 (进行中)"
            
            print(f"\n📌 会话 ID: {session.id}")
            print(f"   摄像头 ID: {session.camera_id}")
            print(f"   开始时间: {session.started_at}")
            print(f"   {duration}")
            print(f"   报警次数: {session.alert_count or 0}")
            print(f"   处理帧数: {session.frame_count or 0}")


def check_events(limit=10):
    """检查最近的事件"""
    print("\n" + "="*60)
    print(f"📝 最近 {limit} 条事件")
    print("="*60)
    
    with SessionLocal() as db:
        events = db.query(Event).order_by(
            Event.created_at.desc()
        ).limit(limit).all()
        
        if not events:
            print("📭 没有事件记录")
            return
        
        for event in events:
            icon = {
                "inference.alert": "🚨",
                "train.progress": "🏋️",
                "dataset.updated": "📦"
            }.get(event.type, "📌")
            
            print(f"\n{icon} [{event.created_at}] {event.type}")
            if event.ref_id:
                print(f"   关联ID: {event.ref_id}")
            if event.payload:
                payload_str = str(event.payload)
                if len(payload_str) > 100:
                    payload_str = payload_str[:100] + "..."
                print(f"   内容: {payload_str}")


def main():
    print("\n🔍 CV平台状态检查工具")
    print("="*60)
    
    cameras = check_cameras()
    
    if cameras:
        check_recent_alerts(minutes=60)
        check_sessions()
        check_events(limit=15)
    
    print("\n" + "="*60)
    print("💡 提示:")
    print("  - 如果摄像头状态是 stopped，在 Web 界面点击启用")
    print("  - 如果状态是 error，查看错误信息并检查配置")
    print("  - 如果没有报警，可能需要调整门线位置或逆行方向")
    print("  - 实时画面: http://localhost:8088 或 http://localhost:8002/api/cameras/{id}/mjpeg")
    print("="*60 + "\n")


if __name__ == "__main__":
    main()
