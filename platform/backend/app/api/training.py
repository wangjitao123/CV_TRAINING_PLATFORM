from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.models import TrainJob, Dataset
from app.schemas import TrainJobIn, TrainJobOut, Resp

router = APIRouter(prefix="/api/training", tags=["training"])


@router.post("", response_model=Resp)
def create_job(body: TrainJobIn, db: Session = Depends(get_db)):
    if not db.get(Dataset, body.dataset_id):
        raise HTTPException(404, "dataset not found")
    job = TrainJob(
        project_id=body.project_id,
        dataset_id=body.dataset_id,
        base_model=body.base_model,
        hyperparams={
            "epochs": body.epochs, "imgsz": body.imgsz,
            "batch": body.batch, **body.extra_hyp,
        },
        status="pending",
    )
    db.add(job); db.commit(); db.refresh(job)

    from app.tasks.train_task import train_model
    r = train_model.delay(job.id)
    job.celery_task_id = r.id
    db.commit()
    return Resp(data=TrainJobOut.model_validate(job))


@router.get("", response_model=Resp)
def list_jobs(project_id: int | None = None, db: Session = Depends(get_db)):
    q = db.query(TrainJob)
    if project_id: q = q.filter(TrainJob.project_id == project_id)
    rows = q.order_by(TrainJob.id.desc()).limit(100).all()
    return Resp(data=[TrainJobOut.model_validate(r) for r in rows])


@router.get("/{jid}", response_model=Resp)
def get_job(jid: int, db: Session = Depends(get_db)):
    j = db.get(TrainJob, jid)
    if not j: raise HTTPException(404)
    return Resp(data=TrainJobOut.model_validate(j))

