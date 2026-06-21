from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional
from app.core.database import get_db
from app.models.models import TrainingOrder, TrainingSession, Pet, TrainingCourse, Staff
from app.schemas.schemas import TrainingOrderOut, TrainingOrderCreate, TrainingOrderStatusChange
from app.routers.auth import get_current_user

router = APIRouter()

VALID_STATUSES = {'active', 'completed', 'paused', 'transferred', 'refunded'}
TERMINAL_STATUSES = {'completed', 'transferred', 'refunded'}

def _enrich_order(order):
    order.remaining_sessions = max(order.total_sessions - order.used_sessions, 0)
    return order

@router.get("", response_model=List[TrainingOrderOut])
def list_orders(status: Optional[str] = None, pet_id: Optional[int] = None, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    q = db.query(TrainingOrder)
    if status: q = q.filter(TrainingOrder.status == status)
    if pet_id: q = q.filter(TrainingOrder.pet_id == pet_id)
    orders = q.order_by(TrainingOrder.created_at.desc()).all()
    for o in orders:
        _enrich_order(o)
    return orders

@router.post("", response_model=TrainingOrderOut)
def create_order(data: TrainingOrderCreate, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    pet = db.query(Pet).filter(Pet.id == data.pet_id).first()
    if not pet: raise HTTPException(status_code=404, detail="宠物不存在")
    course = db.query(TrainingCourse).filter(TrainingCourse.id == data.course_id).first()
    if not course: raise HTTPException(status_code=404, detail="课程不存在")
    trainer = db.query(Staff).filter(Staff.id == data.trainer_id).first()
    if not trainer: raise HTTPException(status_code=404, detail="教练不存在")
    order = TrainingOrder(**data.dict(), total_sessions=course.session_count)
    db.add(order); db.commit(); db.refresh(order)
    return _enrich_order(order)

@router.put("/{oid}", response_model=TrainingOrderOut)
def update_order(oid: int, data: TrainingOrderCreate, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    o = db.query(TrainingOrder).filter(TrainingOrder.id == oid).first()
    if not o: raise HTTPException(status_code=404, detail="订单不存在")
    for k, v in data.dict().items(): setattr(o, k, v)
    db.commit(); db.refresh(o)
    return _enrich_order(o)

@router.patch("/{oid}/status", response_model=TrainingOrderOut)
def change_order_status(oid: int, data: TrainingOrderStatusChange, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    o = db.query(TrainingOrder).filter(TrainingOrder.id == oid).first()
    if not o: raise HTTPException(status_code=404, detail="订单不存在")

    new_status = data.status
    if new_status not in VALID_STATUSES:
        raise HTTPException(status_code=400, detail=f"无效状态: {new_status}")

    if o.status == new_status:
        raise HTTPException(status_code=400, detail="订单已处于该状态")

    if o.status in TERMINAL_STATUSES:
        raise HTTPException(status_code=400, detail=f"订单状态为{o.status}，不可变更")

    if new_status == 'paused':
        if o.status != 'active':
            raise HTTPException(status_code=400, detail="仅进行中订单可停课")
        o.status = 'paused'
        pending = db.query(TrainingSession).filter(
            TrainingSession.order_id == o.id,
            TrainingSession.status == 'scheduled'
        ).all()
        for s in pending:
            s.status = 'cancelled'

    elif new_status == 'transferred':
        if o.status not in ('active', 'paused'):
            raise HTTPException(status_code=400, detail="仅进行中或停课订单可转课")
        if not data.transfer_course_id:
            raise HTTPException(status_code=400, detail="转课需指定目标课程")
        target_course = db.query(TrainingCourse).filter(TrainingCourse.id == data.transfer_course_id).first()
        if not target_course:
            raise HTTPException(status_code=404, detail="目标课程不存在")
        trainer_id = data.transfer_trainer_id or o.trainer_id
        if data.transfer_trainer_id:
            t = db.query(Staff).filter(Staff.id == data.transfer_trainer_id).first()
            if not t: raise HTTPException(status_code=404, detail="目标教练不存在")
        o.status = 'transferred'
        pending = db.query(TrainingSession).filter(
            TrainingSession.order_id == o.id,
            TrainingSession.status == 'scheduled'
        ).all()
        for s in pending:
            s.status = 'cancelled'
        remaining = max(o.total_sessions - o.used_sessions, 0)
        new_order = TrainingOrder(
            pet_id=o.pet_id,
            course_id=data.transfer_course_id,
            trainer_id=trainer_id,
            total_sessions=remaining,
            used_sessions=0,
            amount=0,
            status='active'
        )
        db.add(new_order)

    elif new_status == 'refunded':
        if o.status not in ('active', 'paused'):
            raise HTTPException(status_code=400, detail="仅进行中或停课订单可退款")
        o.status = 'refunded'
        pending = db.query(TrainingSession).filter(
            TrainingSession.order_id == o.id,
            TrainingSession.status == 'scheduled'
        ).all()
        for s in pending:
            s.status = 'cancelled'

    elif new_status == 'active':
        if o.status != 'paused':
            raise HTTPException(status_code=400, detail="仅停课订单可恢复")
        o.status = 'active'

    elif new_status == 'completed':
        if o.status != 'active':
            raise HTTPException(status_code=400, detail="仅进行中订单可完成")
        o.status = 'completed'

    db.commit(); db.refresh(o)
    return _enrich_order(o)

@router.delete("/{oid}")
def delete_order(oid: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    o = db.query(TrainingOrder).filter(TrainingOrder.id == oid).first()
    if not o: raise HTTPException(status_code=404, detail="订单不存在")
    db.delete(o); db.commit()
    return {"message": "订单已删除"}
