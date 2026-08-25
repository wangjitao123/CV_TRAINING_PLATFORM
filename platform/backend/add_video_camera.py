"""
快速添加视频文件进行测试的脚本

用法:
    python add_video_camera.py --video /path/to/video.mp4 --name "测试视频"
"""
import argparse
import sys
import os
from pathlib import Path

# 添加 backend 目录到 Python 路径
backend_dir = Path(__file__).parent
sys.path.insert(0, str(backend_dir))

# 手动加载 .env 文件
env_file = backend_dir.parent / ".env"
if env_file.exists():
    with open(env_file, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                key, value = line.split('=', 1)
                key = key.strip()
                value = value.strip()
                # 移除引号
                if value.startswith(('"', "'")) and value.endswith(('"', "'")):
                    value = value[1:-1]
                # 移除注释
                if '#' in value:
                    value = value.split('#')[0].strip()
                os.environ[key] = value
    print(f"✅ 已加载配置文件: {env_file}")
    
    # 检测是否在本地运行（非 Docker 环境）
    # 如果在本地运行，需要将 Docker 服务名转换为 localhost
    import platform
    is_docker_container = os.path.exists('/.dockerenv') or os.path.exists('/run/.containerenv')
    
    if not is_docker_container:
        # 本地运行，需要转换数据库和 Redis 地址
        mysql_host = os.environ.get('MYSQL_HOST', 'mysql')
        if mysql_host == 'mysql':
            os.environ['MYSQL_HOST'] = 'localhost'
            os.environ['DATABASE_URL'] = 'mysql+pymysql://cv:cv123@localhost:3307/cv_platform?charset=utf8mb4'
            print(f"💡 检测到本地运行模式，使用 localhost:3307 连接 MySQL")
        
        redis_url = os.environ.get('REDIS_URL', '')
        if 'redis://redis:' in redis_url:
            os.environ['REDIS_URL'] = 'redis://localhost:6379/0'
            os.environ['CELERY_BROKER_URL'] = 'redis://localhost:6379/1'
            os.environ['CELERY_RESULT_BACKEND'] = 'redis://localhost:6379/2'
            print(f"💡 检测到本地运行模式，使用 localhost:6379 连接 Redis")
else:
    print(f"⚠️ 警告: 未找到配置文件 {env_file}")

from app.core.db import SessionLocal, init_db
from app.models import Camera, Project


def add_video_camera(video_path: str, name: str, project_id: int = None):
    """添加一个视频文件作为摄像头源"""
    
    # 验证视频文件是否存在
    video_file = Path(video_path)
    if not video_file.exists():
        print(f"❌ 视频文件不存在: {video_path}")
        print(f"💡 提示: 请确保视频文件路径正确")
        return False
    
    # 检查视频文件格式
    supported_formats = ('.mp4', '.avi', '.mov', '.mkv', '.flv', '.wmv')
    if not video_file.suffix.lower() in supported_formats:
        print(f"⚠️ 警告: 视频格式 '{video_file.suffix}' 可能不受支持")
        print(f"💡 支持的格式: {', '.join(supported_formats)}")
    
    # 初始化数据库
    init_db()
    
    with SessionLocal() as db:
        # 如果没有指定项目，使用第一个项目或创建默认项目
        if project_id is None:
            project = db.query(Project).first()
            if not project:
                project = Project(name="默认项目", type="detection")
                db.add(project)
                db.commit()
                db.refresh(project)
                print(f"✅ 创建默认项目: {project.name} (ID: {project.id})")
            project_id = project.id
        
        # 检测运行环境，决定如何存储视频路径
        import platform
        is_docker_container = os.path.exists('/.dockerenv') or os.path.exists('/run/.containerenv')
        
        if is_docker_container:
            # Docker 容器内运行，使用容器内路径
            video_source = f"file://{video_file.absolute()}"
        else:
            # 本地运行，需要转换为 Docker 容器内的路径
            # D:\workspace\label_cv\test_videos -> /test_videos
            abs_path = video_file.absolute()
            if 'D:\\workspace\\label_cv\\test_videos' in str(abs_path) or 'D:/workspace/label_cv/test_videos' in str(abs_path):
                # 转换为容器内的路径
                relative_path = str(abs_path).replace('D:\\workspace\\label_cv\\test_videos', '').replace('D:/workspace/label_cv/test_videos', '')
                video_source = f"file:///test_videos{relative_path.replace(chr(92), '/')}"
            else:
                # 其他路径，尝试使用绝对路径（可能需要额外挂载）
                video_source = f"file://{abs_path}"
            
            print(f"💡 检测到本地运行模式，已将路径转换为容器路径: {video_source}")
        
        # 创建摄像头记录
        camera = Camera(
            project_id=project_id,
            name=name or f"视频: {video_file.name}",
            rtsp=video_source,
            plugin_name="reverse_gate",  # 默认使用逆行检测插件
            enabled=1,
            status="stopped"
        )
        
        db.add(camera)
        db.commit()
        db.refresh(camera)
        
        print(f"✅ 成功添加视频摄像头:")
        print(f"   ID: {camera.id}")
        print(f"   名称: {camera.name}")
        print(f"   视频路径: {video_file.absolute()}")
        print(f"   项目 ID: {camera.project_id}")
        print(f"\n💡 提示: 在 Web 界面启用此摄像头即可开始测试")
        
        return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="添加视频文件作为摄像头源进行测试")
    parser.add_argument("--video", "-v", required=True, help="视频文件路径")
    parser.add_argument("--name", "-n", default=None, help="摄像头名称")
    parser.add_argument("--project", "-p", type=int, default=None, help="项目 ID")
    
    args = parser.parse_args()
    
    success = add_video_camera(args.video, args.name, args.project)
    sys.exit(0 if success else 1)
