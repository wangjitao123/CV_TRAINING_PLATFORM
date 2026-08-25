# 视频测试使用说明

## 快速开始

### 1. 准备视频文件

将你的测试视频文件放到 `D:\workspace\label_cv\test_videos` 目录下，例如：
- test.mp4
- sample.avi
- demo.mov

支持的视频格式：`.mp4`, `.avi`, `.mov`, `.mkv`, `.flv`, `.wmv`

### 2. 添加视频摄像头

在 PowerShell 中执行：

```powershell
cd D:\workspace\label_cv\platform\backend
python add_video_camera.py --video "D:\workspace\label_cv\test_videos\test.mp4" --name "测试视频1"
```

或者使用容器内的路径（如果视频已挂载）：

```powershell
docker exec -it cvmid_api python add_video_camera.py --video "/test_videos/test.mp4" --name "测试视频1"
```

### 3. 重启 inferencer 服务

```powershell
cd D:\workspace\label_cv\platform
docker-compose restart inferencer
```

### 4. 查看日志

```powershell
docker logs cvmid_inferencer -f
```

你应该能看到类似这样的输出：
```
🚀 [cam 1] thread start
📹 [cam 1] 视频文件: /test_videos/test.mp4, 总帧数: 3000, FPS: 30.0
📊 [cam 1] 视频进度: 3.3% (100/3000)
📊 [cam 1] 视频进度: 6.7% (200/3000)
...
🔄 [cam 1] 视频播放完毕，重新从头开始
```

## 常见问题

### Q1: 提示"无法打开视频源"

**原因**：视频文件路径不正确或文件不存在

**解决**：
1. 确认视频文件确实存在
2. 检查路径格式是否正确
3. 如果使用绝对路径，确保路径在容器内可访问

### Q2: 视频播放很慢

**原因**：模型推理速度慢于视频帧率

**解决**：
1. 使用更小的模型（如 yolov8n.pt）
2. 降低视频分辨率
3. 跳帧处理（修改代码，每 N 帧推理一次）

### Q3: 想测试 RTSP 流怎么办？

直接在数据库中将 rtsp 字段改为 RTSP 地址即可：

```sql
UPDATE cameras SET rtsp = 'rtsp://user:pass@ip:554/stream' WHERE id = YOUR_CAMERA_ID;
```

然后重启 inferencer：
```powershell
docker-compose restart inferencer
```

## 高级用法

### 批量添加多个视频

```powershell
cd D:\workspace\label_cv\platform\backend

python add_video_camera.py --video "D:\workspace\label_cv\test_videos\video1.mp4" --name "视频1"
python add_video_camera.py --video "D:\workspace\label_cv\test_videos\video2.mp4" --name "视频2"
python add_video_camera.py --video "D:\workspace\label_cv\test_videos\video3.mp4" --name "视频3"
```

### 指定项目 ID

```powershell
python add_video_camera.py --video "D:\workspace\label_cv\test_videos\test.mp4" --name "测试视频" --project 1
```

### 手动在数据库中配置

```sql
-- 插入视频摄像头记录
INSERT INTO cameras (project_id, name, rtsp, plugin_name, enabled, status) 
VALUES (1, '测试视频', 'file:///test_videos/test.mp4', 'reverse_gate', 1, 'stopped');
```

## 注意事项

1. **视频文件必须在容器内可访问**：通过 docker-compose.yml 中的 volumes 挂载
2. **视频会自动循环播放**：播放完毕后会从头开始
3. **支持同时运行多个视频**：每个视频作为一个独立的摄像头线程
4. **RTSP 和视频文件可以混用**：系统会自动识别类型
