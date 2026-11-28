"""抢救转评估业务接口：濒危等级复核件、暂行采证回执、周五访谈预约和评估证据。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.seed import SCENARIO_FRIDAY
from app.services import rescue_evaluation

router = APIRouter(prefix="/api/rescue", tags=["抢救转评估"])


def _ensure(ok: bool, result: dict[str, Any], status: int = 400) -> dict[str, Any]:
    if not ok:
        raise HTTPException(status_code=status, detail=result.get("message", "操作失败"))
    return result


class OpenReviewPayload(BaseModel):
    proposed_level: str | None = None
    review_matter: str | None = None
    reviewer: str = "保护专员"
    craft_category_id: int | None = None
    evaluation_id: int | None = None


class DecideReviewPayload(BaseModel):
    approved: bool = True
    approved_level: str | None = None
    reviewer: str = "保护专员"
    note: str = ""


class BookingPayload(BaseModel):
    receipt_id: int
    requester: str
    interview_date: str | None = None
    slot: str = rescue_evaluation.DEFAULT_SLOT
    duration: int = rescue_evaluation.INTERVIEW_MINUTES
    category: str | None = None
    matter: str | None = None


class BookingPairPayload(BaseModel):
    interview_date: str | None = None
    slot: str = rescue_evaluation.DEFAULT_SLOT


class WithdrawPayload(BaseModel):
    reason: str = ""


class EvidencePayload(BaseModel):
    evaluation_id: int
    receipt_id: int
    recording_no: str
    source: str
    recorded_on: str | None = None
    duration: int = 60


class ScorePayload(BaseModel):
    evaluation_id: int
    score: str
    used_batch: str
    reviewer: str = "评估员"
    note: str = ""


class RestorePayload(BaseModel):
    recording_no: str
    evaluation_id: int | None = None


@router.get("/matters")
def list_matters(interview_date: str | None = None, team: str | None = None) -> dict[str, Any]:
    """周五取证事项：抢救组和评估员各自打开同一份清单。"""
    if interview_date:
        return rescue_evaluation.friday_matters(interview_date, team=team)
    return rescue_evaluation.friday_matters(team=team)


@router.post("/{rescue_id}/reviews")
def open_review(rescue_id: int, payload: OpenReviewPayload) -> dict[str, Any]:
    """抢救转评估：建立濒危等级复核件（待复核）。"""
    result = rescue_evaluation.open_review(rescue_id, **payload.model_dump())
    return _ensure(result["ok"], result)


@router.get("/reviews")
def list_reviews(rescue_id: int | None = None) -> dict[str, Any]:
    rescue_evaluation.ensure_scenario()
    rows = rescue_evaluation.store.aux_rows(rescue_evaluation.REVIEW)
    if rescue_id:
        rows = [row for row in rows if int(row.get("抢救申请ID", 0)) == rescue_id]
    return {"items": [dict(row) for row in rows], "total": len(rows)}


@router.post("/reviews/{review_id}/decision")
def decide_review(review_id: int, payload: DecideReviewPayload) -> dict[str, Any]:
    """复核结论：通过则按复核件签发暂行采证回执。"""
    result = rescue_evaluation.decide_review(review_id, **payload.model_dump())
    return _ensure(result["ok"], result)


@router.get("/receipts")
def list_receipts(rescue_id: int | None = None) -> dict[str, Any]:
    rescue_evaluation.ensure_scenario()
    rows = rescue_evaluation.store.aux_rows(rescue_evaluation.RECEIPT)
    if rescue_id:
        rows = [row for row in rows if int(row.get("抢救申请ID", 0)) == rescue_id]
    return {"items": [dict(row) for row in rows], "total": len(rows)}


@router.post("/interviews")
def book_interview(payload: BookingPayload) -> dict[str, Any]:
    """凭暂行采证回执预约周五访谈取证。"""
    values = payload.model_dump()
    interview_date = values.pop("interview_date") or SCENARIO_FRIDAY
    result = rescue_evaluation.book_interview(
        values.pop("receipt_id"), interview_date=interview_date, **values)
    return _ensure(result["ok"], result)


@router.post("/interviews/pair")
def book_pair(payload: BookingPairPayload) -> dict[str, Any]:
    """抢救组和评估员同时提交预约：返回谁拿到访谈回执、谁何时能续办。"""
    values = payload.model_dump()
    interview_date = values.pop("interview_date") or SCENARIO_FRIDAY
    result = rescue_evaluation.book_friday_pair(interview_date=interview_date, **values)
    return _ensure(result["ok"], result)


@router.get("/interviews")
def list_interviews(interview_date: str | None = None) -> dict[str, Any]:
    rows = rescue_evaluation.list_bookings(interview_date)
    return {"items": rows, "total": len(rows)}


@router.post("/{rescue_id}/withdraw")
def withdraw(rescue_id: int, payload: WithdrawPayload) -> dict[str, Any]:
    """撤回抢救申请：未发出的取证回执失效，已签收原始采证保留。"""
    result = rescue_evaluation.withdraw_application(rescue_id, reason=payload.reason)
    return _ensure(result["ok"], result)


@router.post("/evidence")
def deliver_evidence(payload: EvidencePayload) -> dict[str, Any]:
    """评估凭有效暂行采证回执签收原始采证。"""
    result = rescue_evaluation.deliver_evidence(**payload.model_dump())
    return _ensure(result["ok"], result)


@router.get("/evidence")
def list_evidence(evaluation_id: int) -> dict[str, Any]:
    rows = rescue_evaluation.evaluation_evidence(evaluation_id)
    return {"items": rows, "total": len(rows)}


@router.get("/evidence/batches")
def list_batches(evaluation_id: int) -> dict[str, Any]:
    rows = rescue_evaluation.approved_batches(evaluation_id)
    return {"items": rows, "total": len(rows)}


@router.post("/score")
def record_score(payload: ScorePayload) -> dict[str, Any]:
    """正式评分并说明实际采用的获准采证批次。"""
    result = rescue_evaluation.record_score(**payload.model_dump())
    return _ensure(result["ok"], result)


@router.post("/recordings/restore")
def restore_recording(payload: RestorePayload) -> dict[str, Any]:
    """按原编号还原已签收录音，保留录音编号和来源。"""
    result = rescue_evaluation.restore_recording(**payload.model_dump())
    return _ensure(result["ok"], result)
