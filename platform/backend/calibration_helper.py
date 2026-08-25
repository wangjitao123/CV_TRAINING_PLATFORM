"""
可视化标定辅助工具

功能：
1. 从视频中提取关键帧
2. 显示画面并允许交互式选择门线位置
3. 生成配置建议

注意：此脚本需要在有 GUI 支持的环境中运行（非 Docker 容器内）
"""
import sys
import os
from pathlib import Path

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

import cv2
import yaml
from app.core.db import SessionLocal
from app.models import Camera


class CalibrationHelper:
    def __init__(self, camera_id: int):
        self.camera_id = camera_id
        self.frame = None
        self.points = []
        self.window_name = f"Camera {camera_id} Calibration"
        
    def load_video_frame(self):
        """加载摄像头的第一帧"""
        with SessionLocal() as db:
            cam = db.get(Camera, self.camera_id)
            if not cam:
                print(f"❌ 摄像头 ID={self.camera_id} 不存在")
                return False
            
            source = cam.rtsp
            if source.startswith("file://"):
                source = source[7:]
            
            print(f"📹 加载视频: {source}")
            cap = cv2.VideoCapture(source)
            
            if not cap.isOpened():
                print(f"❌ 无法打开视频源")
                return False
            
            ret, self.frame = cap.read()
            cap.release()
            
            if not ret:
                print(f"❌ 无法读取视频帧")
                return False
            
            print(f"✅ 视频帧尺寸: {self.frame.shape[1]}x{self.frame.shape[0]}")
            return True
    
    def mouse_callback(self, event, x, y, flags, param):
        """鼠标点击回调"""
        if event == cv2.EVENT_LBUTTONDOWN:
            self.points.append((x, y))
            print(f"📍 点击位置: ({x}, {y})")
            
            # 在画面上标记
            frame_copy = self.frame.copy()
            for i, pt in enumerate(self.points):
                cv2.circle(frame_copy, pt, 8, (0, 255, 0), -1)
                cv2.putText(frame_copy, str(i+1), (pt[0]+10, pt[1]-10),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
            
            # 如果已经有两个点，画线
            if len(self.points) == 2:
                cv2.line(frame_copy, self.points[0], self.points[1], (0, 0, 255), 3)
                cv2.putText(frame_copy, "Gate Line", 
                           ((self.points[0][0]+self.points[1][0])//2, 
                            (self.points[0][1]+self.points[1][1])//2 - 20),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
                
                print(f"\n✅ 门线已确定:")
                print(f"   起点: {self.points[0]}")
                print(f"   终点: {self.points[1]}")
                print(f"   配置: gate_line: [{list(self.points[0])}, {list(self.points[1])}]")
                print(f"\n💡 按 's' 保存配置，按 'r' 重新开始，按 'q' 退出")
            
            cv2.imshow(self.window_name, frame_copy)
    
    def run(self):
        """运行标定工具"""
        if not self.load_video_frame():
            return
        
        # 创建窗口
        cv2.namedWindow(self.window_name)
        cv2.setMouseCallback(self.window_name, self.mouse_callback)
        
        print("\n" + "="*60)
        print("🎯 标定说明")
        print("="*60)
        print("1. 在画面上点击两个点来定义门线")
        print("2. 第一个点是门线起点，第二个点是门线终点")
        print("3. 按 'r' 重新开始选择")
        print("4. 按 's' 保存配置到 YAML 文件")
        print("5. 按 'q' 退出")
        print("="*60 + "\n")
        
        while True:
            display_frame = self.frame.copy()
            
            # 显示已选择的点
            for i, pt in enumerate(self.points):
                cv2.circle(display_frame, pt, 8, (0, 255, 0), -1)
                cv2.putText(display_frame, str(i+1), (pt[0]+10, pt[1]-10),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
            
            # 显示连线
            if len(self.points) == 2:
                cv2.line(display_frame, self.points[0], self.points[1], (0, 0, 255), 3)
            
            # 显示提示信息
            if len(self.points) == 0:
                cv2.putText(display_frame, "Click point 1 (gate line start)", 
                           (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            elif len(self.points) == 1:
                cv2.putText(display_frame, "Click point 2 (gate line end)", 
                           (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            
            cv2.imshow(self.window_name, display_frame)
            
            key = cv2.waitKey(1) & 0xFF
            
            if key == ord('q'):
                break
            elif key == ord('r'):
                self.points = []
                print("🔄 重新开始")
            elif key == ord('s'):
                if len(self.points) == 2:
                    self.save_config()
                    break
        
        cv2.destroyAllWindows()
    
    def save_config(self):
        """保存配置到 YAML 文件"""
        with SessionLocal() as db:
            cam = db.get(Camera, self.camera_id)
            if not cam:
                return
            
            config = {
                "camera_id": self.camera_id,
                "camera_name": cam.name,
                "video_source": cam.rtsp,
                "calibrated_gate_line": [list(self.points[0]), list(self.points[1])],
                "frame_size": [self.frame.shape[1], self.frame.shape[0]],
                "recommended_configs": [
                    {
                        "scenario": "从上往下逆行",
                        "reverse_dir": "down",
                        "description": "人员从上往下穿越门线算逆行"
                    },
                    {
                        "scenario": "从下往上逆行",
                        "reverse_dir": "up",
                        "description": "人员从下往上穿越门线算逆行"
                    }
                ],
                "usage": "选择合适的 reverse_dir，然后通过 API 或 Web 界面应用配置"
            }
            
            output_file = f"calibration_cam{self.camera_id}.yaml"
            with open(output_file, 'w', encoding='utf-8') as f:
                yaml.dump(config, f, allow_unicode=True, default_flow_style=False)
            
            print(f"\n✅ 配置已保存到: {output_file}")
            print(f"\n📋 下一步:")
            print(f"  1. 编辑 {output_file}，选择合适的 reverse_dir")
            print(f"  2. 使用 API 应用配置:")
            print(f"     curl -X PUT http://localhost:8002/api/cameras/{self.camera_id} \\")
            print(f"       -H \"Content-Type: application/json\" \\")
            print(f"       -d \"{{\\\"plugin_config\\\":{{\\\"gate_line\\\":{config['calibrated_gate_line']},\\\"reverse_dir\\\":\\\"down\\\"}}}}\"")


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="可视化标定辅助工具")
    parser.add_argument("camera_id", type=int, help="摄像头 ID")
    
    args = parser.parse_args()
    
    print("\n🔧 启动标定辅助工具")
    print("="*60)
    
    helper = CalibrationHelper(args.camera_id)
    helper.run()


if __name__ == "__main__":
    main()
