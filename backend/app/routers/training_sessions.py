from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime
from app.core.database import get_db
from app.models.models import TrainingSession, TrainingOrder, Staff
from app.schemas.schemas import TrainingSessionOut, TrainingSessionCreate
from app.routers.auth import get_current_user

router = APIRouter()

INACTIVE_ORDER_STATUSES = {'paused', 'transferred', 'refunded'}


def _recalc_used_sessions(db: Session, order: TrainingOrder) -> int:
    count = db.query(TrainingSession).filter(
        TrainingSession.order_id == order.id,
        TrainingSession.status != 'cancelled'
    ).count()
    order.used_sessions = count
    if order.status not in INACTIVE_ORDER_STATUSES:
        if count >= order.total_sessions:
            order.status = 'completed'
        elif order.status == 'completed' and count < order.total_sessions:
            order.status = 'active'
    return count


@router.get("", response_model=List[TrainingSessionOut])
def list_sessions(order_id: Optional[int] = None, trainer_id: Optional[int] = None, active_only: bool = False, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    q = db.query(TrainingSession)
    if order_id: q = q.filter(TrainingSession.order_id == order_id)
    if trainer_id: q = q.filter(TrainingSession.trainer_id == trainer_id)
    if active_only:
        q = q.join(TrainingOrder).filter(TrainingOrder.status == 'active')
    return q.order_by(TrainingSession.session_date.asc()).all()


@router.post("", response_model=TrainingSessionOut)
def create_session(data: TrainingSessionCreate, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    order = db.query(TrainingOrder).filter(TrainingOrder.id == data.order_id).first()
    if not order: raise HTTPException(status_code=404, detail="训练订单不存在")
    if order.status in INACTIVE_ORDER_STATUSES:
        raise HTTPException(status_code=400, detail=f"订单状态为{order.status}，无法新增课时")
    trainer = db.query(Staff).filter(Staff.id == data.trainer_id).first()
    if not trainer: raise HTTPException(status_code=404, detail="教练不存在")
    s = TrainingSession(**data.dict()); db.add(s)
    db.flush()
    _recalc_used_sessions(db, order)
    db.commit(); db.refresh(s); return s


@router.put("/{sid}", response_model=TrainingSessionOut)
def update_session(sid: int, data: TrainingSessionCreate, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    s = db.query(TrainingSession).filter(TrainingSession.id == sid).first()
    if not s: raise HTTPException(status_code=404, detail="课时记录不存在")
    old_order_id = s.order_id
    for k, v in data.dict().items(): setattr(s, k, v)
    db.flush()
    affected_order_ids = {old_order_id}
    if data.order_id and data.order_id != old_order_id:
        affected_order_ids.add(data.order_id)
    for oid in affected_order_ids:
        o = db.query(TrainingOrder).filter(TrainingOrder.id == oid).first()
        if o:
            _recalc_used_sessions(db, o)
    db.commit(); db.refresh(s); return s


@router.delete("/{sid}")
def delete_session(sid: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    s = db.query(TrainingSession).filter(TrainingSession.id == sid).first()
    if not s: raise HTTPException(status_code=404, detail="课时记录不存在")
    order = s.order
    db.delete(s)
    db.flush()
    if order:
        _recalc_used_sessions(db, order)
    db.commit()
    return {"message": "课时记录已删除"}
