from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.labelstudio import ls_client
from app.models import Project
from app.schemas import ProjectIn, ProjectOut, Resp

router = APIRouter(prefix="/api/projects", tags=["projects"])


@router.post("", response_model=Resp)
def create_project(body: ProjectIn, db: Session = Depends(get_db)):
    if db.query(Project).filter(Project.name == body.name).first():
        raise HTTPException(400, "项目名已存在")

    p = Project(name=body.name, type=body.type, description=body.description)
    db.add(p); db.flush()

    # 同步在 Label Studio 里建一个 project（如果配了 token）
    ls_err = None
    try:
        if ls_client.token:
            p.ls_project_id = ls_client.create_project(
                title=f"[{p.id}] {p.name}", task_type=p.type
            )
        else:
            ls_err = "LS_API_TOKEN 未配置"
    except Exception as e:
        ls_err = f"LS 建项目失败: {e}"
        print(f"⚠️ {ls_err}")

    db.commit(); db.refresh(p)
    return Resp(data=ProjectOut.model_validate(p), msg=ls_err or "ok")


@router.get("", response_model=Resp)
def list_projects(db: Session = Depends(get_db)):
    rows = db.query(Project).order_by(Project.id.desc()).all()
    return Resp(data=[ProjectOut.model_validate(r) for r in rows])


@router.get("/{pid}", response_model=Resp)
def get_project(pid: int, db: Session = Depends(get_db)):
    p = db.get(Project, pid)
    if not p: raise HTTPException(404)
    return Resp(data=ProjectOut.model_validate(p))


@router.delete("/{pid}", response_model=Resp)
def delete_project(pid: int, db: Session = Depends(get_db)):
    p = db.get(Project, pid)
    if not p: raise HTTPException(404)
    db.delete(p); db.commit()
    return Resp(msg="deleted")


@router.get("/{pid}/labelstudio_url", response_model=Resp)
def labelstudio_url(pid: int, db: Session = Depends(get_db)):
    """前端 iframe 嵌入 Label Studio 用。"""
    p = db.get(Project, pid)
    if not p: raise HTTPException(404)
    if not p.ls_project_id:
        raise HTTPException(400, "该项目未在 Label Studio 创建")
    return Resp(data={"url": ls_client.public_url(p.ls_project_id)})


@router.post("/{pid}/sync_to_labelstudio", response_model=Resp)
def sync_to_labelstudio(pid: int, db: Session = Depends(get_db)):
    """给历史上 ls_project_id 为空的项目补建 LS 项目。幂等。"""
    p = db.get(Project, pid)
    if not p: raise HTTPException(404)
    if p.ls_project_id:
        return Resp(data={"ls_project_id": p.ls_project_id}, msg="already linked")
    if not ls_client.token:
        raise HTTPException(500, "LS_API_TOKEN 未配置")
    try:
        p.ls_project_id = ls_client.create_project(
            title=f"[{p.id}] {p.name}", task_type=p.type
        )
        db.commit(); db.refresh(p)
    except Exception as e:
        raise HTTPException(500, f"LS 建项目失败: {e}")
    return Resp(data={"ls_project_id": p.ls_project_id}, msg="ok")


