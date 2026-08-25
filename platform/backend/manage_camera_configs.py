"""
摄像头配置管理工具

功能：
1. 导出摄像头配置到 YAML 文件
2. 从 YAML 文件导入配置
3. 批量应用配置模板
4. 生成标定报告
"""
import sys
import os
import yaml
from pathlib import Path
from datetime import datetime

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
                os.environ[key.strip()] = value.strip()

from app.core.db import SessionLocal
from app.models import Camera


def export_camera_config(camera_id: int = None, output_file: str = None):
    """导出摄像头配置到 YAML 文件"""
    
    with SessionLocal() as db:
        if camera_id:
            cameras = [db.get(Camera, camera_id)]
        else:
            cameras = db.query(Camera).all()
        
        if not cameras:
            print("❌ 没有找到摄像头")
            return False
        
        config_data = {
            "export_time": datetime.now().isoformat(),
            "total_cameras": len(cameras),
            "cameras": []
        }
        
        for cam in cameras:
            cam_config = {
                "id": cam.id,
                "name": cam.name,
                "rtsp": cam.rtsp,
                "plugin_name": cam.plugin_name,
                "model_id": cam.model_id,
                "plugin_config": cam.plugin_config or {},
                "enabled": cam.enabled,
                "notes": f"摄像头 {cam.name} 的配置"
            }
            config_data["cameras"].append(cam_config)
        
        # 生成输出文件名
        if not output_file:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_file = f"camera_configs_{timestamp}.yaml"
        
        # 写入 YAML 文件
        with open(output_file, 'w', encoding='utf-8') as f:
            yaml.dump(config_data, f, allow_unicode=True, default_flow_style=False)
        
        print(f"✅ 成功导出 {len(cameras)} 个摄像头配置")
        print(f"📄 配置文件: {output_file}")
        print(f"\n💡 提示:")
        print(f"  - 可以编辑此文件后用于其他环境")
        print(f"  - 使用 --import 参数导入配置")
        
        return True


def import_camera_config(input_file: str, update_existing: bool = False):
    """从 YAML 文件导入摄像头配置"""
    
    if not Path(input_file).exists():
        print(f"❌ 配置文件不存在: {input_file}")
        return False
    
    # 读取配置文件
    with open(input_file, 'r', encoding='utf-8') as f:
        config_data = yaml.safe_load(f)
    
    cameras_config = config_data.get("cameras", [])
    if not cameras_config:
        print("❌ 配置文件中没有摄像头数据")
        return False
    
    print(f"📋 准备导入 {len(cameras_config)} 个摄像头配置")
    
    with SessionLocal() as db:
        success_count = 0
        skip_count = 0
        error_count = 0
        
        for cam_cfg in cameras_config:
            try:
                camera_id = cam_cfg.get("id")
                
                if update_existing and camera_id:
                    # 更新现有摄像头
                    cam = db.get(Camera, camera_id)
                    if cam:
                        cam.name = cam_cfg.get("name", cam.name)
                        cam.plugin_config = cam_cfg.get("plugin_config", cam.plugin_config)
                        cam.plugin_name = cam_cfg.get("plugin_name", cam.plugin_name)
                        cam.model_id = cam_cfg.get("model_id", cam.model_id)
                        print(f"  ✅ 更新摄像头 ID={camera_id}: {cam.name}")
                        success_count += 1
                    else:
                        print(f"  ⚠️  跳过不存在的摄像头 ID={camera_id}")
                        skip_count += 1
                else:
                    # 创建新摄像头（去掉 ID，让数据库自动生成）
                    new_cam = Camera(
                        name=cam_cfg.get("name"),
                        rtsp=cam_cfg.get("rtsp"),
                        plugin_name=cam_cfg.get("plugin_name"),
                        plugin_config=cam_cfg.get("plugin_config", {}),
                        model_id=cam_cfg.get("model_id"),
                        enabled=cam_cfg.get("enabled", 0),
                        status="stopped"
                    )
                    db.add(new_cam)
                    db.flush()  # 获取生成的 ID
                    print(f"  ✅ 创建摄像头 ID={new_cam.id}: {new_cam.name}")
                    success_count += 1
                    
            except Exception as e:
                print(f"  ❌ 处理失败: {cam_cfg.get('name', 'Unknown')} - {str(e)}")
                error_count += 1
                db.rollback()
        
        db.commit()
        
        print(f"\n📊 导入结果:")
        print(f"  ✅ 成功: {success_count}")
        print(f"  ⏭️  跳过: {skip_count}")
        print(f"  ❌ 失败: {error_count}")
        
        return success_count > 0


def generate_calibration_template(camera_id: int, output_file: str = None):
    """生成标定模板文件"""
    
    with SessionLocal() as db:
        cam = db.get(Camera, camera_id)
        if not cam:
            print(f"❌ 摄像头 ID={camera_id} 不存在")
            return False
        
        template = {
            "camera_id": camera_id,
            "camera_name": cam.name,
            "video_source": cam.rtsp,
            "calibration_guide": {
                "step1": "打开视频，观察人员移动方向",
                "step2": "确定需要检测的区域（门口、通道等）",
                "step3": "在画面中画一条线作为门线",
                "step4": "确定哪个方向的穿越算逆行",
                "step5": "测试并调整参数"
            },
            "recommended_configs": [
                {
                    "scenario": "水平门线 - 从上往下逆行",
                    "gate_line": [[200, 400], [1080, 400]],
                    "reverse_dir": "down",
                    "description": "适合门口场景，人员从内往外走算正常，从外往里走算逆行"
                },
                {
                    "scenario": "水平门线 - 从下往上逆行",
                    "gate_line": [[200, 400], [1080, 400]],
                    "reverse_dir": "up",
                    "description": "适合门口场景，人员从外往里走算正常，从内往外走算逆行"
                },
                {
                    "scenario": "垂直门线 - 从右往左逆行",
                    "gate_line": [[640, 100], [640, 600]],
                    "reverse_dir": "left",
                    "description": "适合左右通道场景"
                },
                {
                    "scenario": "垂直门线 - 从左往右逆行",
                    "gate_line": [[640, 100], [640, 600]],
                    "reverse_dir": "right",
                    "description": "适合左右通道场景"
                }
            ],
            "current_config": {
                "plugin_config": cam.plugin_config or {}
            }
        }
        
        if not output_file:
            output_file = f"calibration_template_cam{camera_id}.yaml"
        
        with open(output_file, 'w', encoding='utf-8') as f:
            yaml.dump(template, f, allow_unicode=True, default_flow_style=False)
        
        print(f"✅ 生成标定模板: {output_file}")
        print(f"\n📖 使用说明:")
        print(f"  1. 查看 recommended_configs 中的推荐配置")
        print(f"  2. 根据实际情况选择合适的场景")
        print(f"  3. 修改 gate_line 坐标以匹配实际画面")
        print(f"  4. 使用 API 或 Web 界面应用配置")
        
        return True


def batch_apply_config(template_file: str, camera_ids: list = None):
    """批量应用配置到多个摄像头"""
    
    if not Path(template_file).exists():
        print(f"❌ 模板文件不存在: {template_file}")
        return False
    
    with open(template_file, 'r', encoding='utf-8') as f:
        template = yaml.safe_load(f)
    
    plugin_config = template.get("plugin_config", {})
    if not plugin_config:
        print("❌ 模板中没有 plugin_config")
        return False
    
    with SessionLocal() as db:
        if camera_ids:
            cameras = [db.get(Camera, cid) for cid in camera_ids]
            cameras = [c for c in cameras if c is not None]
        else:
            cameras = db.query(Camera).all()
        
        if not cameras:
            print("❌ 没有找到摄像头")
            return False
        
        print(f"🔄 批量应用配置到 {len(cameras)} 个摄像头")
        
        for cam in cameras:
            # 合并配置（保留原有配置，只更新提供的字段）
            current_config = cam.plugin_config or {}
            current_config.update(plugin_config)
            cam.plugin_config = current_config
            
            print(f"  ✅ 更新摄像头 ID={cam.id}: {cam.name}")
        
        db.commit()
        print(f"\n✅ 批量配置完成")
        
        return True


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="摄像头配置管理工具")
    parser.add_argument("--export", "-e", action="store_true", help="导出摄像头配置")
    parser.add_argument("--import", "-i", dest="import_file", type=str, help="导入配置文件")
    parser.add_argument("--template", "-t", type=int, help="生成标定模板（指定摄像头ID）")
    parser.add_argument("--batch", "-b", type=str, help="批量应用配置（指定模板文件）")
    parser.add_argument("--camera-id", "-c", type=int, help="指定摄像头ID")
    parser.add_argument("--output", "-o", type=str, help="输出文件路径")
    parser.add_argument("--update", "-u", action="store_true", help="导入时更新现有摄像头")
    parser.add_argument("--camera-ids", type=str, help="批量操作时的摄像头ID列表（逗号分隔）")
    
    args = parser.parse_args()
    
    if args.export:
        export_camera_config(args.camera_id, args.output)
    
    elif args.import_file:
        import_camera_config(args.import_file, args.update)
    
    elif args.template:
        generate_calibration_template(args.template, args.output)
    
    elif args.batch:
        camera_ids = None
        if args.camera_ids:
            camera_ids = [int(x.strip()) for x in args.camera_ids.split(",")]
        batch_apply_config(args.batch, camera_ids)
    
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
