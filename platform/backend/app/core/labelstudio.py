"""与 Label Studio 通信的轻量客户端。

只覆盖 Phase 0 必需操作：
  - 创建 project（带 label config）
  - 把图片导入为 task（用 MinIO 预签名 URL）
  - 拉取 annotations（用于同步进我们 DB）
  - 读取/合并 label config（让预标推送时自动补上缺失类）
"""
from typing import Any, Optional
import re
import xml.etree.ElementTree as ET
import requests

from app.core.config import settings


# 给新 Label 自动分配的颜色（循环使用，足够区分肉眼）
_DEFAULT_LABEL_COLORS = [
    "#FF0000", "#00B050", "#4472C4", "#7030A0", "#FF8C00",
    "#1F77B4", "#2CA02C", "#D62728", "#9467BD", "#17BECF",
    "#E377C2", "#BCBD22", "#8C564B", "#7F7F7F", "#AEC7E8",
]


# 不同任务类型的默认 LS Label Config（XML）
# 真实业务里类别表应该来自 project.label_classes，这里给个起步默认
LABEL_CONFIG = {
    # 对象检测：矩形框
    "detection": """
<View>
  <Image name="image" value="$image" zoom="true"/>
  <RectangleLabels name="label" toName="image">
    <Label value="person" background="#FF0000"/>
  </RectangleLabels>
</View>""",

    # 图像分割：多边形
    "segmentation": """
<View>
  <Image name="image" value="$image" zoom="true"/>
  <PolygonLabels name="label" toName="image" strokeWidth="2" pointSize="small" opacity="0.6">
    <Label value="object" background="#FF6600"/>
  </PolygonLabels>
</View>""",

    # 图像分类：单选
    "classification": """
<View>
  <Image name="image" value="$image"/>
  <Choices name="label" toName="image" choice="single" showInLine="true">
    <Choice value="positive"/>
    <Choice value="negative"/>
  </Choices>
</View>""",

    # 行为识别：视频时间轴 + 标签
    "video_action": """
<View>
  <Header value="给视频片段标动作类别"/>
  <Video name="video" value="$video"/>
  <TimelineLabels name="label" toName="video">
    <Label value="walk" background="#1f77b4"/>
    <Label value="run"  background="#ff7f0e"/>
    <Label value="fall" background="#d62728"/>
  </TimelineLabels>
</View>""",
}

# value 字段：图片任务用 image；视频任务用 video
LS_DATA_KEY = {
    "detection": "image", "segmentation": "image", "classification": "image",
    "video_action": "video",
}


class LSClient:
    def __init__(self):
        self.base = settings.ls_url.rstrip("/")
        self.token = settings.ls_api_token
        if not self.token:
            print("⚠️ LS_API_TOKEN 未设置，Label Studio 相关接口将报 401")

    def _headers(self):
        return {"Authorization": f"Token {self.token}",
                "Content-Type": "application/json"}

    def create_project(self, title: str, task_type: str = "detection",
                       label_config: Optional[str] = None) -> int:
        cfg = label_config or LABEL_CONFIG.get(task_type, LABEL_CONFIG["detection"])
        r = requests.post(
            f"{self.base}/api/projects",
            headers=self._headers(),
            json={"title": title, "label_config": cfg},
            timeout=10,
        )
        r.raise_for_status()
        return r.json()["id"]

    def import_tasks(self, ls_project_id: int, items: list[dict]) -> Any:
        """items 形如 [{"image": "<presigned_url>", "_meta": {...}}, ...]"""
        r = requests.post(
            f"{self.base}/api/projects/{ls_project_id}/import",
            headers=self._headers(),
            json=items,
            timeout=30,
        )
        r.raise_for_status()
        return r.json()

    def list_annotations(self, ls_project_id: int) -> list[dict]:
        r = requests.get(
            f"{self.base}/api/projects/{ls_project_id}/export?exportType=JSON",
            headers={"Authorization": f"Token {self.token}"},
            timeout=30,
        )
        r.raise_for_status()
        return r.json()

    def public_url(self, ls_project_id: int) -> str:
        """嵌入到前端 iframe 用的浏览器可访问 URL。"""
        return f"{settings.ls_public_url}/projects/{ls_project_id}/data"

    # ---------- label config 读 / 改 ----------
    def get_label_config(self, ls_project_id: int) -> str:
        """拿到 LS 项目当前的 label_config（XML 字符串）。"""
        r = requests.get(
            f"{self.base}/api/projects/{ls_project_id}",
            headers=self._headers(),
            timeout=10,
        )
        r.raise_for_status()
        return r.json().get("label_config") or ""

    def update_label_config(self, ls_project_id: int, label_config: str) -> dict:
        """覆盖 LS 项目的 label_config。"""
        r = requests.patch(
            f"{self.base}/api/projects/{ls_project_id}",
            headers=self._headers(),
            json={"label_config": label_config},
            timeout=15,
        )
        r.raise_for_status()
        return r.json()

    def ensure_rectangle_labels(self, ls_project_id: int,
                                wanted: list[str]) -> tuple[list[str], str]:
        """确保 RectangleLabels 节点里包含 wanted 中的全部类名。
        缺失的类会被追加进去并提交回 LS。
        返回：(本次新增的类名列表, 最终 label_config 字符串)
        """
        wanted = [w for w in (wanted or []) if w]
        if not wanted:
            cfg = self.get_label_config(ls_project_id)
            return [], cfg

        cfg = self.get_label_config(ls_project_id)
        if not cfg.strip():
            return [], cfg

        try:
            root = ET.fromstring(cfg)
        except ET.ParseError:
            # 配置不是合法 XML，不冒险改写
            return [], cfg

        rect = root.find(".//RectangleLabels")
        if rect is None:
            # 当前项目不是检测类型（比如分割/分类），就不动
            return [], cfg

        existing = {(lbl.get("value") or "").strip() for lbl in rect.findall("Label")}
        missing = [w for w in wanted if w not in existing]
        if not missing:
            return [], cfg

        # 给新类追加 <Label/>，并配上颜色
        used_colors = {(lbl.get("background") or "").upper() for lbl in rect.findall("Label")}
        color_pool = [c for c in _DEFAULT_LABEL_COLORS if c.upper() not in used_colors] \
                     or list(_DEFAULT_LABEL_COLORS)

        for i, name in enumerate(missing):
            color = color_pool[i % len(color_pool)]
            ET.SubElement(rect, "Label", {"value": name, "background": color})

        new_cfg = ET.tostring(root, encoding="unicode")
        # ET 会把根节点压成一行，给个轻量美化（可选）
        new_cfg = re.sub(r"><", ">\n  <", new_cfg)

        try:
            self.update_label_config(ls_project_id, new_cfg)
        except Exception as e:
            print(f"⚠️ 更新 LS label_config 失败: {e}")
            return [], cfg
        return missing, new_cfg


ls_client = LSClient()

