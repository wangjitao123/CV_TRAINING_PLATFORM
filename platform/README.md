# 🤖 CV 标注 + 训练中台

> **职责清晰**：本平台只负责 **数据标注 + 模型训练 + 模型管理 + 模型下发**。
> 视频监控、RTSP 接入、业务规则、报警 由**下游推理平台**负责。本平台通过 HTTP 把训练好的模型推到它们那边即可。

## 📌 核心能力

```
┌──────────────────────────────────────────────────────────┐
│  本平台                                                   │
│  ① 项目 / 数据集                                          │
│  ② 标注（嵌入 Label Studio）                              │
│  ③ 训练（Celery + YOLOv8，自动登记到模型库）               │
│  ④ 模型库（注册表 + 版本 + 下载 + 测试推断）                │
│  ⑤ 模型分发  ──HTTP──►  下游推理平台                       │
└──────────────────────────────────────────────────────────┘
                                │
                                ▼
                      下游推理平台（已有）
                      （视频监控/RTSP/规则/报警）
```

## ✨ 已实现的接口

| 大类 | 已交付 | 接口入口 |
|---|---|---|
| **项目** | CRUD + 自动在 LS 建项目 | `/api/projects` |
| **数据集** | CRUD + 视频抽帧 + 推送 LS + AI 预标 | `/api/datasets` |
| **图像** | 上传 / 列表 / 删除（MinIO 存储） | `/api/images` |
| **标注** | 列表 / 删除 / 从 Label Studio 同步 | `/api/annotations` |
| **训练** | 创建任务 → Celery 异步训练 → 注册模型 | `/api/training` |
| **模型** | 注册表 / 导入 / 下载 / 同步推断（测试） | `/api/models` |
| **模型分发** ★ | 下发目标 CRUD + 一键推送 + 历史记录 | `/api/distribution` |
| **系统** | 平台统计 / 事件流 / 任务进度 | `/api/system` |

> 备注：`/api/plugins`、`/api/cameras` 是 Phase 2 留下来的"可选实时推理"接口，**默认不启用**（`docker-compose.yml` 里已注释 `inferencer` 容器）。如果需要在平台内做模型试跑/demo，再开启。

## 🏗 架构

```
浏览器 ──► Nginx(8088) ─► Vue3 SPA
              │           ▲
              ▼           │ 反代 /api
         FastAPI(8002) ──► MySQL(3307)
              ├──► MinIO(9000)   对象存储（权重 + 图像）
              ├──► Redis(6379)   Celery broker
              ├──► Celery Worker 训练 / 预标 / 抽帧
              ├──► Label Studio  Web 标注（嵌入 iframe）
              └──► HTTP/HTTPS ──► 下游推理平台（POST /api/models/receive）
```

## 🚀 快速开始

```powershell
cd D:\workspace\label_cv\platform
copy .env.example .env
docker compose up -d --build
```

打开：
- **🎨 控制台**：http://localhost:8088
- API 文档：http://localhost:8002/docs
- Label Studio：http://localhost:8080
- MinIO：http://localhost:9001

## 🔄 端到端流程（典型）

```
①  控制台 → 项目管理 → 新建项目「防尘门人员逆行」
②  数据集 → 新建 → 上传图片 / 视频抽帧
③  数据集 → AI 预标 → 推到 Label Studio → 人工修正 → 同步回平台
④  训练任务 → 新建 → 选数据集 → 设超参 → 提交
⑤  模型库 → 看新模型 → 测试推断（拖图看框）
⑥  模型分发 → 配置「下游推理平台」目标（一次性）
⑦  模型库 → 推送下游 → ✅ 完成
   下游平台收到模型后自己接 RTSP 跑业务，与本平台无关。
```

## 🎯 核心：模型分发 API 协议

### 配置下发目标

控制台 → 「模型分发」→ 新建目标：

| 字段 | 说明 | 示例 |
|---|---|---|
| name | 唯一标识 | `prod_inferencer` |
| base_url | 下游平台域名 | `https://infer.mycorp.com` |
| push_path | 接收接口路径 | `/api/models/receive` |
| auth_type | 鉴权方式 | bearer / api_key / basic / none |
| auth_value | token 等 | `eyJhbGc...` |
| push_mode | 推送模式 | **url**（推荐）/ file |
| extra_headers | 自定义头 | `{"X-Tenant":"abc"}` |

### push_mode = "url"（推荐）

平台向下游发送：
```http
POST {base_url}{push_path}
Content-Type: application/json
Authorization: Bearer xxx

{
  "model_id": 12,
  "name": "防尘门_person",
  "version": "v3",
  "framework": "ultralytics",
  "arch": "yolov8n",
  "task_type": "detection",
  "metrics": { "mAP50": 0.92 },
  "weight_url": "https://minio/.../best.pt?X-Amz-...",
  "weight_oss_key": "models/12/best.pt"
}
```

下游平台从 `weight_url` 自己下载权重即可（7 天有效）。

### push_mode = "file"

平台向下游发送 `multipart/form-data`：
```
POST {base_url}{push_path}
Content-Type: multipart/form-data
file: <best.pt 二进制>
model_id, name, version, framework, arch, task_type, metrics: 表单字段
```

### 下游平台需要实现的接口（参考）

```python
@app.post("/api/models/receive")
def receive(payload):
    if payload.get("weight_url"):
        weight = http.get(payload["weight_url"]).content   # url 模式
    else:
        weight = request.files["file"].read()              # file 模式
    save(payload["name"], payload["version"], weight)
    return {"ok": True}
```

## 📁 目录结构

```
platform/
├── docker-compose.yml
├── .env.example
├── README.md
├── backend/
│   ├── Dockerfile / requirements.txt
│   └── app/
│       ├── main.py
│       ├── models.py             # 含 distribution_targets / distributions
│       ├── schemas.py
│       ├── core/                 # config / db / minio / jwt / labelstudio
│       ├── api/
│       │   ├── projects.py / datasets.py / images.py / annotations.py
│       │   ├── training.py / models_zoo.py / system.py
│       │   ├── distribution.py   ★ 模型下发
│       │   └── plugins.py / cameras.py   (可选 · 默认禁用)
│       ├── tasks/                # Celery
│       ├── plugins/              (可选)
│       └── inferencer/           (可选)
└── frontend/
    └── src/views/
        ├── Dashboard.vue / Projects.vue
        ├── DatasetList.vue / DatasetDetail.vue / Annotation.vue
        ├── Training.vue
        ├── Models.vue            含「推送下游」按钮
        ├── Distribution.vue ★    下发目标 + 历史
        └── Events.vue
```

## 🗺 路线图

- ✅ Phase 0 — FastAPI 脚手架 + 全部基础接口
- ✅ Phase 1 — Vue3 控制台
- ⚠️ Phase 2 — 业务插件 / 多摄像头实时推理（**已完成代码，但默认禁用**，定位上不属于本平台）
- ✅ **Phase 3 — 模型分发**（本次完成，把训练成果推给下游推理平台）
- 🔜 Phase 4 — 用户/权限/多租户：User/Role/Permission，RBAC 到项目级
- 🔜 Phase 5 — MLOps：模型 A/B、指标看板、训练自动重跑、数据漂移检测
- 🔜 Phase 6 — 数据集版本（DVC 风格的 Snapshot）

## 💻 前端开发模式（热更新）

```powershell
cd platform/frontend
npm install --registry=https://registry.npmmirror.com
npm run dev    # http://localhost:5173, vite 自动代理 /api → 8002
```

## 🐛 排错

| 现象 | 处理 |
|---|---|
| `api` 起不来 | `docker compose logs api` 等 mysql ready |
| LS 接口 401 | `.env` 里 `LS_API_TOKEN` 没填，去 LS 拿 token 重启 |
| 模型推送 SSL 报错 | 下游用了自签证书：`distribution.py` 里 `httpx.Client(verify=False)` 已默认关闭校验 |
| 模型推送超时 | 大权重建议用 `push_mode=url`，下游自己拉 |
| 想做模型试跑 | 取消 `docker-compose.yml` 里 `inferencer` 容器注释，路由里把 `cameras/plugins` 的 `hidden:true` 去掉 |

