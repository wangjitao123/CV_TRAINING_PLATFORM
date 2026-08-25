"""标注：本平台标注存 annotations 表；同时支持从 Label Studio 同步回来。"""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.labelstudio import ls_client
from app.models import Annotation, Image, Project, Dataset
from app.schemas import AnnotationOut, Resp

router = APIRouter(prefix="/api/annotations", tags=["annotations"])


@router.get("", response_model=Resp)
def list_anns(image_id: int, db: Session = Depends(get_db)):
    rows = db.query(Annotation).filter(Annotation.image_id == image_id).all()
    return Resp(data=[AnnotationOut.model_validate(r) for r in rows])


@router.delete("/{aid}", response_model=Resp)
def delete_ann(aid: int, db: Session = Depends(get_db)):
    a = db.get(Annotation, aid)
    if not a: raise HTTPException(404)
    db.delete(a); db.commit()
    return Resp(msg="deleted")


# ----------- 从 Label Studio 拉取标注同步回我们的 DB -----------
@router.post("/sync_from_ls/{project_id}", response_model=Resp)
def sync_from_ls(project_id: int, db: Session = Depends(get_db)):
    proj = db.get(Project, project_id)
    if not proj: raise HTTPException(404)
    if not proj.ls_project_id:
        raise HTTPException(400, "项目未关联 Label Studio")

    tasks = ls_client.list_annotations(proj.ls_project_id)
    n = 0
    for t in tasks:
        meta = (t.get("data") or {}).get("_meta") or {}
        image_id = meta.get("image_id")
        if not image_id:
            continue
        img = db.get(Image, int(image_id))
        if not img:
            continue
        # 清空旧的 manual 标注，避免重复
        db.query(Annotation).filter(
            Annotation.image_id == image_id,
            Annotation.source == "manual"
        ).delete()
        for ann in t.get("annotations", []):
            for r in ann.get("result", []):
                v = r.get("value", {})
                rtype = r.get("type")

                # ---------- 检测：矩形框 ----------
                if rtype == "rectanglelabels":
                    x = v["x"] / 100.0; y = v["y"] / 100.0
                    w = v["width"] / 100.0; h = v["height"] / 100.0
                    label = (v.get("rectanglelabels") or ["unknown"])[0]
                    db.add(Annotation(
                        image_id=image_id, type="bbox", class_name=label,
                        data={"cx": x + w/2, "cy": y + h/2, "w": w, "h": h},
                        source="manual", confidence=1.0,
                    )); n += 1

                # ---------- 分割：多边形 ----------
                elif rtype == "polygonlabels":
                    # LS polygon 点是 [[x%, y%], ...]，转像素
                    W = img.width or 1; H = img.height or 1
                    pts_pct = v.get("points") or []
                    pts_px = [[p[0] / 100.0 * W, p[1] / 100.0 * H] for p in pts_pct]
                    label = (v.get("polygonlabels") or ["unknown"])[0]
                    db.add(Annotation(
                        image_id=image_id, type="polygon", class_name=label,
                        data={"points": pts_px},
                        source="manual", confidence=1.0,
                    )); n += 1

                # ---------- 分类：单/多选 ----------
                elif rtype == "choices":
                    for label in v.get("choices") or []:
                        db.add(Annotation(
                            image_id=image_id, type="classification",
                            class_name=label, data={},
                            source="manual", confidence=1.0,
                        )); n += 1

                # ---------- 视频时间轴：行为识别 ----------
                # LS Video TimelineLabels：value = {"ranges":[{"start":sec,"end":sec}], "timelinelabels":["walk"]}
                elif rtype == "timelinelabels":
                    label = (v.get("timelinelabels") or ["unknown"])[0]
                    for rng in (v.get("ranges") or []):
                        # 这里把片段写到 video_clips 表
                        from app.models import VideoClip
                        # _meta 中应该带 video_oss_key
                        vkey = meta.get("video_oss_key", "")
                        if vkey:
                            db.add(VideoClip(
                                dataset_id=meta.get("dataset_id") or img.dataset_id,
                                video_oss_key=vkey,
                                filename=meta.get("filename", ""),
                                start_sec=float(rng.get("start", 0)),
                                end_sec=float(rng.get("end", 0)),
                                label=label,
                                source="ls_sync",
                            )); n += 1
    db.commit()
    return Resp(data={"synced": n})

