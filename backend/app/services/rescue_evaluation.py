"""濒危抢救 → 传承评估 流转：濒危等级复核件、暂行采证回执、周五访谈预约与证据签收。

这一层承载的是抢救组和评估组之间的业务差异：
- 抢救项目只有提交复核、撤回等动作；是否要赶在下次评估前采证，由“濒危等级复核件”给出结论。
- 复核通过时签发“暂行采证回执”，回执只对复核件标出的技艺门类和复核事项有效。
- 传承评估凭回执预约访谈取证，正式评分时必须写明实际采用的采证批次。
- 撤回申请后，该次未发出的回执立即失效，不能当成已交付证据。
- 已经签收给评估的原始采证（录音编号 + 来源）不因后续等级下调而丢失。
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from app.seed import SCENARIO_ARTISAN_ID, SCENARIO_EVALUATION_ID, SCENARIO_FRIDAY
from app.store import store

# 濒危等级由轻到重；等级更高意味着更需要优先抢救，但不改变访谈名额。
LEVEL_ORDER = ["无危", "易危", "濒危", "极度濒危"]

REVIEW = "reviews"
RECEIPT = "receipts"
BOOKING = "bookings"
RECORDING = "recordings"
EVIDENCE = "eval_evidence"

VALID_RECEIPT_STATUSES = {"已发出", "已预约", "已交付"}

DEFAULT_SLOT = "09:00-10:00"
INTERVIEW_MINUTES = 60

# 场景中两项抢录申请对应的抢救项目 id。
SCENARIO_RESCUE_IDS = (4, 5)
RESCUE_TEAM = "抢救组"
EVALUATION_TEAM = "评估员"


# ── 基础工具 ────────────────────────────────────────────────────

def _next_id(name: str) -> int:
    rows = store.aux_rows(name)
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1


def _next_serial(name: str, prefix: str) -> str:
    rows = store.aux_rows(name)
    return f"{prefix}-{len(rows) + 1:04d}"


def _latest(name: str, **conditions: Any) -> dict[str, Any] | None:
    rows = [
        row for row in store.aux_rows(name)
        if all(str(row.get(key)) == str(value) for key, value in conditions.items())
    ]
    return rows[-1] if rows else None


def _all(name: str, **conditions: Any) -> list[dict[str, Any]]:
    return [
        row for row in store.aux_rows(name)
        if all(str(row.get(key)) == str(value) for key, value in conditions.items())
    ]


def _today() -> str:
    return date.today().isoformat()


def _level_rank(level: str) -> int:
    try:
        return LEVEL_ORDER.index(level)
    except ValueError:
        return -1


def _is_friday(value: str) -> bool:
    try:
        return date.fromisoformat(value).weekday() == 4
    except ValueError:
        return False


def _next_friday(value: str) -> str:
    try:
        return (date.fromisoformat(value) + timedelta(days=7)).isoformat()
    except ValueError:
        return value


def _receipt_valid(receipt: dict[str, Any] | None) -> bool:
    return bool(receipt) and receipt.get("状态") in VALID_RECEIPT_STATUSES


def _receipt_delivered(receipt: dict[str, Any]) -> bool:
    """回执是否已有签收给评估的原始采证：这类证据撤回后仍要保留。"""
    if receipt.get("状态") == "已交付":
        return True
    return any(
        row.get("状态") in ("已签收", "已还原")
        for row in _all(EVIDENCE, 回执ID=receipt["id"])
    )


def _next_interview_receipt_no() -> str:
    used = sum(1 for row in store.aux_rows(BOOKING) if row.get("访谈回执号"))
    return f"IVR-2026-{used + 1:04d}"


def _review_approved(review: dict[str, Any] | None) -> bool:
    return bool(review) and review.get("状态") == "已复核"


# ── 场景种子 ────────────────────────────────────────────────────

def ensure_scenario() -> None:
    """补齐抢救转评估场景的辅助台账（幂等）。

    第一项申请（抢救项目 4）昨天已完成一次采证，录音 REC-20261127-01 已签收给评估；
    周五 09:00-10:00 的访谈只留了一场，第一项已预占但访谈回执尚未签。
    """
    if store.aux_rows(REVIEW):
        return

    replay_date = "2026-11-27"
    review = {
        "id": 1,
        "复核编号": "RVW-2026-0001",
        "抢救申请ID": 4,
        "申请登记编号": "EMER-URG-0001",
        "原濒危等级": "濒危",
        "拟定濒危等级": "濒危",
        "核定濒危等级": "濒危",
        "技艺门类ID": 4,
        "技艺门类": "竹编技艺",
        "复核事项": "紧急口述是否在下次评估前采证",
        "状态": "已复核",
        "复核人": "保护专员·陈",
        "复核日期": "2026-11-26",
        "复核结论": "同意在下次传承评估前完成紧急口述采证",
        "关联评估ID": SCENARIO_EVALUATION_ID,
        "created_at": "2026-11-26T09:00:00",
    }
    store.aux_rows(REVIEW).append(review)

    # 第二项申请的濒危等级更正：复核件待复核，等级拟由“濒危”升为“极度濒危”。
    store.aux_rows(REVIEW).append({
        "id": 2,
        "复核编号": "RVW-2026-0002",
        "抢救申请ID": 5,
        "申请登记编号": "EMER-URG-0002",
        "原濒危等级": "濒危",
        "拟定濒危等级": "极度濒危",
        "核定濒危等级": None,
        "技艺门类ID": 4,
        "技艺门类": "竹编技艺",
        "复核事项": "紧急口述是否在下次评估前采证",
        "状态": "待复核",
        "复核人": "保护专员·陈",
        "复核日期": None,
        "复核结论": "",
        "关联评估ID": SCENARIO_EVALUATION_ID,
        "created_at": "2026-11-28T08:30:00",
    })

    receipt = {
        "id": 1,
        "回执编号": "PEC-2026-0001",
        "采证批次": "PEC-2026-0001",
        "复核件ID": 1,
        "抢救申请ID": 4,
        "申请登记编号": "EMER-URG-0001",
        "技艺门类ID": 4,
        "技艺门类": "竹编技艺",
        "复核事项": "紧急口述是否在下次评估前采证",
        "濒危等级": "濒危",
        "状态": "已交付",
        "签发日期": "2026-11-26",
        "有效期至": "2026-12-31",
        "关联评估ID": SCENARIO_EVALUATION_ID,
        "备注": "暂行采证：仅限本回执标出的技艺门类和复核事项",
    }
    store.aux_rows(RECEIPT).append(receipt)

    store.aux_rows(BOOKING).append({
        "id": 1,
        "预约编号": "BKG-2026-0001",
        "回执ID": 1,
        "抢救申请ID": 4,
        "申请方": RESCUE_TEAM,
        "访谈对象ID": SCENARIO_ARTISAN_ID,
        "访谈日期": SCENARIO_FRIDAY,
        "时段": DEFAULT_SLOT,
        "时长分钟": INTERVIEW_MINUTES,
        "状态": "已预留",
        "访谈回执号": None,
        "已签收": False,
        "候补顺位": None,
        "可续办日期": None,
        "提交顺序": 0,
        "created_at": "2026-11-27T16:30:00",
        "备注": "第一项已开始预约，访谈回执尚未签",
    })

    store.aux_rows(RECORDING).append({
        "id": 1,
        "录音编号": "REC-20261127-01",
        "来源": "抢救组现场采录·周阿炳口述史访谈",
        "抢救申请ID": 4,
        "回执ID": 1,
        "采证批次": "PEC-2026-0001",
        "录音日期": replay_date,
        "时长分钟": 58,
        "状态": "已签收",
        "签收对象": f"传承评估 EVAL-{SCENARIO_EVALUATION_ID:04d}",
        "关联评估ID": SCENARIO_EVALUATION_ID,
        "签收日期": replay_date,
        "存储位置": "/records/2026/REC-20261127-01.wav",
    })
    store.aux_rows(EVIDENCE).append({
        "id": 1,
        "评估ID": SCENARIO_EVALUATION_ID,
        "回执ID": 1,
        "采证批次": "PEC-2026-0001",
        "录音编号": "REC-20261127-01",
        "来源": "抢救组现场采录·周阿炳口述史访谈",
        "签收日期": replay_date,
        "状态": "已签收",
    })


# ── 复核件 ──────────────────────────────────────────────────────

def open_review(
    rescue_id: int,
    *,
    proposed_level: str | None = None,
    review_matter: str | None = None,
    reviewer: str = "保护专员",
    craft_category_id: int | None = None,
    evaluation_id: int | None = None,
) -> dict[str, Any]:
    """为抢救项目建立濒危等级复核件，进入“待复核”。

    复核件是签发暂行采证回执的唯一入口；没有复核结论就不能发出回执。
    """
    ensure_scenario()
    rescue = store.find("emer_rescue", rescue_id)
    if rescue is None:
        return {"ok": False, "message": f"抢救项目 {rescue_id} 不存在"}
    if rescue.get("status") == "已撤回":
        return {"ok": False, "message": "已撤回的抢救申请不能提交复核"}

    existing = _latest(REVIEW, 抢救申请ID=rescue_id, 状态="待复核")
    if existing:
        return {"ok": False, "message": f"抢救申请已有待复核件 {existing['复核编号']}，请先处理"}

    category_id = craft_category_id or rescue.get("门类ID")
    category = store.find("craft_category", int(category_id)) if category_id else None
    if category is None:
        return {"ok": False, "message": "抢救申请未关联技艺门类，无法确定暂行采证范围"}

    level = proposed_level or str(rescue.get("濒危等级") or "")
    if level not in LEVEL_ORDER:
        return {"ok": False, "message": f"濒危等级「{level}」不在认可范围内：{'、'.join(LEVEL_ORDER)}"}

    matter = (review_matter or rescue.get("复核事项")
              or "紧急口述是否在下次评估前采证")
    review = {
        "id": _next_id(REVIEW),
        "复核编号": _next_serial(REVIEW, "RVW-2026"),
        "抢救申请ID": rescue_id,
        "申请登记编号": rescue.get("登记编号", ""),
        "原濒危等级": rescue.get("濒危等级"),
        "拟定濒危等级": level,
        "核定濒危等级": None,
        "技艺门类ID": category["id"],
        "技艺门类": category.get("门类名称", ""),
        "复核事项": matter,
        "状态": "待复核",
        "复核人": reviewer,
        "复核日期": None,
        "复核结论": "",
        "关联评估ID": evaluation_id or rescue.get("关联评估ID"),
        "created_at": _today(),
    }
    store.aux_rows(REVIEW).append(review)
    rescue["status"] = "待复核"
    rescue["pending"] = True
    rescue["复核状态"] = "待复核"
    return {
        "ok": True,
        "message": f"抢救申请 {rescue.get('登记编号')} 已提交濒危等级复核件 {review['复核编号']}",
        "review": review,
    }


def decide_review(
    review_id: int,
    *,
    approved: bool = True,
    approved_level: str | None = None,
    reviewer: str = "保护专员",
    note: str = "",
) -> dict[str, Any]:
    """复核结论：通过时按复核件标出的门类和事项签发暂行采证回执。"""
    ensure_scenario()
    review = store.aux_find(REVIEW, review_id)
    if review is None:
        return {"ok": False, "message": f"复核件 {review_id} 不存在"}
    if review.get("状态") != "待复核":
        return {"ok": False, "message": f"复核件 {review['复核编号']} 当前为{review.get('状态')}，不能重复复核"}

    rescue = store.find("emer_rescue", int(review["抢救申请ID"]))
    if rescue is None:
        return {"ok": False, "message": "复核件对应的抢救申请不存在"}
    if rescue.get("status") == "已撤回":
        return {"ok": False, "message": "抢救申请已撤回，复核件不能再签发采证回执"}

    level = approved_level or review.get("拟定濒危等级")
    if level not in LEVEL_ORDER:
        return {"ok": False, "message": f"核定濒危等级「{level}」不在认可范围内"}

    review["复核人"] = reviewer
    review["复核日期"] = _today()
    review["核定濒危等级"] = level

    if not approved:
        review["状态"] = "已驳回"
        review["复核结论"] = note or "不同意在下次评估前采证"
        rescue["status"] = "已确认"
        rescue["pending"] = False
        rescue["复核状态"] = "已驳回"
        return {
            "ok": True,
            "message": f"复核件 {review['复核编号']} 已驳回，不签发暂行采证回执",
            "review": review,
            "receipt": None,
        }

    review["状态"] = "已复核"
    review["复核结论"] = note or f"同意按{level}等级在下次评估前暂行采证"
    rescue["濒危等级"] = level
    rescue["复核状态"] = "已复核"
    rescue["status"] = "已确认"
    rescue["pending"] = False

    receipt = {
        "id": _next_id(RECEIPT),
        "回执编号": _next_serial(RECEIPT, "PEC-2026"),
        "复核件ID": review["id"],
        "抢救申请ID": rescue["id"],
        "申请登记编号": rescue.get("登记编号", ""),
        "技艺门类ID": review["技艺门类ID"],
        "技艺门类": review["技艺门类"],
        "复核事项": review["复核事项"],
        "濒危等级": level,
        "状态": "已发出",
        "签发日期": _today(),
        "有效期至": "2026-12-31",
        "关联评估ID": review.get("关联评估ID"),
        "备注": "暂行采证：仅限本回执标出的技艺门类和复核事项",
    }
    receipt["采证批次"] = receipt["回执编号"]
    store.aux_rows(RECEIPT).append(receipt)
    return {
        "ok": True,
        "message": (
            f"复核件 {review['复核编号']} 已复核，签发暂行采证回执 {receipt['回执编号']}"
            f"（门类：{receipt['技艺门类']}；事项：{receipt['复核事项']}）"
        ),
        "review": review,
        "receipt": receipt,
    }


# ── 周五取证事项与预约 ──────────────────────────────────────────

def _matter_view(rescue: dict[str, Any], interview_date: str) -> dict[str, Any]:
    rescue_id = int(rescue["id"])
    review = _latest(REVIEW, 抢救申请ID=rescue_id)
    receipt = _latest(RECEIPT, 抢救申请ID=rescue_id)
    booking = _latest(BOOKING, 抢救申请ID=rescue_id, 访谈日期=interview_date)
    team = RESCUE_TEAM if rescue_id == SCENARIO_RESCUE_IDS[0] else EVALUATION_TEAM
    eligible = _receipt_valid(receipt) and _review_approved(review)
    return {
        "抢救申请ID": rescue_id,
        "登记编号": rescue.get("登记编号"),
        "抢救方案": rescue.get("抢救方案"),
        "濒危等级": rescue.get("濒危等级"),
        "实施团队": rescue.get("实施团队"),
        "申请方": team,
        "复核状态": rescue.get("复核状态") or (review or {}).get("状态", "未复核"),
        "复核件编号": (review or {}).get("复核编号"),
        "回执编号": (receipt or {}).get("回执编号"),
        "采证批次": (receipt or {}).get("采证批次"),
        "门类": (receipt or {}).get("技艺门类"),
        "复核事项": (receipt or {}).get("复核事项"),
        "回执状态": (receipt or {}).get("状态", "未发出"),
        "符合暂行采证要求": eligible,
        "预约状态": (booking or {}).get("状态", "未预约"),
        "访谈回执号": (booking or {}).get("访谈回执号"),
        "候补顺位": (booking or {}).get("候补顺位"),
        "可续办日期": (booking or {}).get("可续办日期"),
        "预约编号": (booking or {}).get("预约编号"),
    }


def friday_matters(
    interview_date: str = SCENARIO_FRIDAY,
    *,
    team: str | None = None,
) -> dict[str, Any]:
    """打开周五的取证事项：两项申请共用同一位老艺人、同一场一小时访谈。"""
    ensure_scenario()
    if not _is_friday(interview_date):
        return {"ok": False, "message": f"{interview_date} 不是周五，老艺人只能周五到场"}
    artisan = store.find("artisan", SCENARIO_ARTISAN_ID)
    matters = []
    for rescue_id in SCENARIO_RESCUE_IDS:
        rescue = store.find("emer_rescue", rescue_id)
        if rescue is None:
            continue
        view = _matter_view(rescue, interview_date)
        if team and view["申请方"] != team:
            continue
        matters.append(view)
    return {
        "ok": True,
        "date": interview_date,
        "weekday": "周五",
        "slot": DEFAULT_SLOT,
        "capacity": 1,
        "duration_minutes": INTERVIEW_MINUTES,
        "artisan": {
            "id": SCENARIO_ARTISAN_ID,
            "姓名": (artisan or {}).get("姓名", "周阿炳"),
            "限制": "周五只能参加一场一小时访谈",
        },
        "teams": [RESCUE_TEAM, EVALUATION_TEAM],
        "matters": matters,
    }


def _slot_occupants(artisan_id: int, interview_date: str, slot: str) -> list[dict[str, Any]]:
    return [
        row for row in store.aux_rows(BOOKING)
        if int(row.get("访谈对象ID", 0)) == int(artisan_id)
        and row.get("访谈日期") == interview_date
        and row.get("时段") == slot
        and row.get("状态") in ("已预留", "已确认")
    ]


def _next_free_friday(artisan_id: int, after_date: str, slot: str) -> str:
    candidate = _next_friday(after_date)
    for _ in range(52):
        if not _slot_occupants(artisan_id, candidate, slot):
            return candidate
        candidate = _next_friday(candidate)
    return candidate


def _validate_booking_request(
    receipt: dict[str, Any] | None,
    *,
    interview_date: str,
    duration: int,
    category: str | None,
    matter: str | None,
) -> str | None:
    if receipt is None:
        return "暂行采证回执不存在，不能预约取证"
    if not _receipt_valid(receipt):
        return f"回执 {receipt.get('回执编号')} 当前为{receipt.get('状态')}，不能预约取证"
    if not _is_friday(interview_date):
        return f"{interview_date} 不是周五，老艺人只能周五到场"
    if int(duration) != INTERVIEW_MINUTES:
        return "老艺人周五只能参加一场一小时访谈，时长必须为 60 分钟"
    if category and category != receipt.get("技艺门类"):
        return f"该暂行采证回执只用于「{receipt.get('技艺门类')}」，不能用于「{category}」"
    if matter and matter != receipt.get("复核事项"):
        return f"该暂行采证回执只用于复核事项「{receipt.get('复核事项')}」，不能用于「{matter}」"
    return None


def book_interview(
    receipt_id: int,
    *,
    requester: str,
    interview_date: str = SCENARIO_FRIDAY,
    slot: str = DEFAULT_SLOT,
    duration: int = INTERVIEW_MINUTES,
    category: str | None = None,
    matter: str | None = None,
) -> dict[str, Any]:
    """凭暂行采证回执提交周五访谈预约。

    同一个周五只有一场一小时访谈：已预留的第一项优先转正；另一个团队进入候补，
    并给出下一次可续办的周五。等级更高不会额外产生第二个名额。
    """
    ensure_scenario()
    receipt = store.aux_find(RECEIPT, receipt_id)
    error = _validate_booking_request(
        receipt, interview_date=interview_date, duration=duration,
        category=category, matter=matter)
    if error:
        return {"ok": False, "message": error}
    assert receipt is not None

    rescue = store.find("emer_rescue", int(receipt["抢救申请ID"]))
    if rescue is None:
        return {"ok": False, "message": "回执对应的抢救申请不存在"}
    if rescue.get("status") == "已撤回":
        return {"ok": False, "message": "抢救申请已撤回，其未发出的取证回执不能用于预约"}

    artisan_id = int(rescue.get("传承人ID") or SCENARIO_ARTISAN_ID)
    existing = _latest(
        BOOKING, 回执ID=receipt_id, 访谈日期=interview_date, 时段=slot)
    if existing and existing.get("状态") == "已确认":
        return {
            "ok": True,
            "message": f"{requester} 已经取得 {interview_date} {slot} 访谈回执 "
                       f"{existing.get('访谈回执号')}",
            "booking": existing,
            "interview_receipt_no": existing.get("访谈回执号"),
            "reschedule_date": None,
        }

    occupants = _slot_occupants(artisan_id, interview_date, slot)

    # 第一项已预留的预约在同时提交时优先转正；申请人是谁都不改变这个先占事实。
    hold = next(
        (row for row in occupants
         if row.get("状态") == "已预留" and int(row.get("回执ID", 0)) == int(receipt_id)),
        None,
    )
    other_holds = [
        row for row in occupants
        if row.get("状态") == "已预留" and int(row.get("回执ID", 0)) != int(receipt_id)
    ]

    if hold is None and (occupants or other_holds):
        # 名额已被别人占住：进入候补，给出可续办日期。
        waitlist_count = sum(
            1 for row in store.aux_rows(BOOKING)
            if row.get("访谈日期") == interview_date
            and row.get("时段") == slot
            and row.get("状态") == "候补"
        )
        reschedule = _next_free_friday(artisan_id, interview_date, slot)
        if existing is None:
            existing = {
                "id": _next_id(BOOKING),
                "预约编号": _next_serial(BOOKING, "BKG-2026"),
                "回执ID": receipt_id,
                "抢救申请ID": receipt["抢救申请ID"],
                "申请方": requester,
                "访谈对象ID": artisan_id,
                "访谈日期": interview_date,
                "时段": slot,
                "时长分钟": int(duration),
                "状态": "候补",
                "访谈回执号": None,
                "已签收": False,
                "候补顺位": None,
                "可续办日期": None,
                "提交顺序": len(store.aux_rows(BOOKING)) + 1,
                "created_at": _today(),
                "备注": "同一位老艺人周五只能参加一场一小时访谈",
            }
            store.aux_rows(BOOKING).append(existing)
        existing.update({
            "状态": "候补",
            "候补顺位": waitlist_count + 1,
            "可续办日期": reschedule,
            "申请方": requester,
        })
        return {
            "ok": True,
            "booked": False,
            "message": (
                f"{requester} 未约上 {interview_date} {slot} 的访谈，"
                f"已进入候补（第 {existing['候补顺位']} 位），可于 {reschedule} 续办"
            ),
            "booking": existing,
            "interview_receipt_no": None,
            "reschedule_date": reschedule,
        }

    # 名额可用：新预约直接确认，或把已有的预留转正。
    if existing is None:
        existing = {
            "id": _next_id(BOOKING),
            "预约编号": _next_serial(BOOKING, "BKG-2026"),
            "回执ID": receipt_id,
            "抢救申请ID": receipt["抢救申请ID"],
            "申请方": requester,
            "访谈对象ID": artisan_id,
            "访谈日期": interview_date,
            "时段": slot,
            "时长分钟": int(duration),
            "状态": "已确认",
            "访谈回执号": None,
            "已签收": False,
            "候补顺位": None,
            "可续办日期": None,
            "提交顺序": len(store.aux_rows(BOOKING)) + 1,
            "created_at": _today(),
            "备注": "",
        }
        store.aux_rows(BOOKING).append(existing)
    interview_receipt_no = existing.get("访谈回执号") or _next_interview_receipt_no()
    existing.update({
        "状态": "已确认",
        "访谈回执号": interview_receipt_no,
        "申请方": requester,
        "候补顺位": None,
        "可续办日期": None,
    })
    if receipt.get("状态") == "已发出":
        receipt["状态"] = "已预约"
    return {
        "ok": True,
        "booked": True,
        "message": (
            f"{requester} 已取得 {interview_date} {slot} 的访谈回执 {interview_receipt_no}"
            f"（凭 {receipt['回执编号']} 暂行采证）"
        ),
        "booking": existing,
        "interview_receipt_no": interview_receipt_no,
        "reschedule_date": None,
    }


def book_friday_pair(
    *,
    interview_date: str = SCENARIO_FRIDAY,
    slot: str = DEFAULT_SLOT,
) -> dict[str, Any]:
    """抢救组和评估员同时提交周五取证预约：先结算已有的预留，再按提交顺序排位。"""
    ensure_scenario()
    if not _is_friday(interview_date):
        return {"ok": False, "message": f"{interview_date} 不是周五，老艺人只能周五到场"}

    requests: list[dict[str, Any]] = []
    for rescue_id, team in zip(SCENARIO_RESCUE_IDS, (RESCUE_TEAM, EVALUATION_TEAM)):
        rescue = store.find("emer_rescue", rescue_id)
        receipt = _latest(RECEIPT, 抢救申请ID=rescue_id)
        if rescue is None or not _receipt_valid(receipt):
            requests.append({
                "requester": team,
                "receipt_id": None,
                "error": f"{team} 的暂行采证回执尚未发出或已失效，无法预约",
            })
            continue
        requests.append({
            "requester": team,
            "receipt_id": int(receipt["id"]),
            "error": None,
        })

    results: list[dict[str, Any]] = []
    for request in requests:
        if request["error"]:
            results.append({
                "ok": False, "message": request["error"], "requester": request["requester"],
                "booked": False, "interview_receipt_no": None, "reschedule_date": None,
            })
            continue
        result = book_interview(
            request["receipt_id"], requester=request["requester"],
            interview_date=interview_date, slot=slot)
        result["requester"] = request["requester"]
        results.append(result)

    winner = next((row for row in results if row.get("interview_receipt_no")), None)
    loser = next((row for row in results if row.get("reschedule_date")), None)
    return {
        "ok": True,
        "date": interview_date,
        "slot": slot,
        "capacity": 1,
        "duration_minutes": INTERVIEW_MINUTES,
        "results": results,
        "interview_receipt_holder": (winner or {}).get("requester"),
        "interview_receipt_no": (winner or {}).get("interview_receipt_no"),
        "waitlisted": (loser or {}).get("requester"),
        "reschedule_date": (loser or {}).get("reschedule_date"),
    }


def list_bookings(interview_date: str | None = None) -> list[dict[str, Any]]:
    ensure_scenario()
    rows = store.aux_rows(BOOKING)
    if interview_date:
        rows = [row for row in rows if row.get("访谈日期") == interview_date]
    return [dict(row) for row in rows]


# ── 撤回与证据效力 ──────────────────────────────────────────────

def withdraw_application(
    rescue_id: int,
    *,
    reason: str = "",
) -> dict[str, Any]:
    """撤回抢救申请：未发出的暂行采证回执同时失效，未签的预约取消。"""
    ensure_scenario()
    rescue = store.find("emer_rescue", rescue_id)
    if rescue is None:
        return {"ok": False, "message": f"抢救项目 {rescue_id} 不存在"}
    if rescue.get("status") == "已撤回":
        return {"ok": False, "message": "该抢救申请已经撤回"}

    rescue["status"] = "已撤回"
    rescue["pending"] = False
    rescue["abnormal"] = True
    rescue["复核状态"] = "已撤回"
    rescue["备注说明"] = (str(rescue.get("备注说明") or "") + f"；撤回原因：{reason}").strip("；")

    invalidated: list[str] = []
    preserved: list[str] = []
    for receipt in _all(RECEIPT, 抢救申请ID=rescue_id):
        if _receipt_delivered(receipt):
            # 已签收给评估的原始采证继续有效，保留录音编号和来源。
            preserved.append(receipt["回执编号"])
            continue
        if receipt.get("状态") not in ("已失效", "已撤回"):
            receipt["状态"] = "已失效"
            receipt["失效原因"] = reason or "抢救申请已撤回"
            invalidated.append(receipt["回执编号"])

    cancelled: list[str] = []
    for booking in _all(BOOKING, 抢救申请ID=rescue_id):
        if booking.get("状态") in ("已预留", "候补") or (
            booking.get("状态") == "已确认" and not booking.get("已签收")
        ):
            booking["状态"] = "已取消"
            booking["取消原因"] = "抢救申请已撤回"
            cancelled.append(booking.get("预约编号", ""))

    for review in _all(REVIEW, 抢救申请ID=rescue_id, 状态="待复核"):
        review["状态"] = "已终止"
        review["复核结论"] = "抢救申请撤回，复核终止"

    return {
        "ok": True,
        "message": (
            f"抢救申请 {rescue.get('登记编号')} 已撤回；"
            f"失效回执 {len(invalidated)} 份，取消预约 {len(cancelled)} 条，"
            f"已签收原始采证保留 {len(preserved)} 份"
        ),
        "invalidated_receipts": invalidated,
        "preserved_receipts": preserved,
        "cancelled_bookings": cancelled,
    }


def deliver_evidence(
    evaluation_id: int,
    *,
    receipt_id: int,
    recording_no: str,
    source: str,
    recorded_on: str | None = None,
    duration: int = 60,
) -> dict[str, Any]:
    """评估凭有效暂行采证回执签收原始采证，登记录音编号和来源。"""
    ensure_scenario()
    evaluation = store.find("evaluation", evaluation_id)
    if evaluation is None:
        return {"ok": False, "message": f"评估报告 {evaluation_id} 不存在"}
    receipt = store.aux_find(RECEIPT, receipt_id)
    if not _receipt_valid(receipt):
        return {"ok": False, "message": "该回执未发出或已失效，不能作为已交付证据"}
    assert receipt is not None

    rescue = store.find("emer_rescue", int(receipt["抢救申请ID"]))
    if rescue is None or rescue.get("status") == "已撤回":
        return {"ok": False, "message": "抢救申请已撤回，其未发出的取证回执不能交付证据"}

    if receipt.get("关联评估ID") and int(receipt["关联评估ID"]) != evaluation_id:
        return {"ok": False, "message": "回执不属于该评估，不能跨评估交付"}

    # 凭据只能用于它标出的技艺门类和复核事项。
    category_id = evaluation.get("门类ID")
    if category_id and int(category_id) != int(receipt["技艺门类ID"]):
        return {
            "ok": False,
            "message": f"回执仅限「{receipt['技艺门类']}」，不能用于评估门类「{evaluation.get('门类名称')}」",
        }
    evaluation_matter = evaluation.get("复核事项")
    if evaluation_matter and evaluation_matter != receipt.get("复核事项"):
        return {
            "ok": False,
            "message": f"回执仅限复核事项「{receipt['复核事项']}」，不能用于「{evaluation_matter}」",
        }
    if not str(recording_no or "").strip():
        return {"ok": False, "message": "原始采证必须登记录音编号"}
    if not str(source or "").strip():
        return {"ok": False, "message": "原始采证必须登记来源"}

    recording = next(
        (row for row in store.aux_rows(RECORDING) if row.get("录音编号") == recording_no),
        None,
    )
    if recording is None:
        recording = {
            "id": _next_id(RECORDING),
            "录音编号": recording_no,
            "来源": source,
            "抢救申请ID": receipt["抢救申请ID"],
            "回执ID": receipt_id,
            "采证批次": receipt["采证批次"],
            "录音日期": recorded_on or _today(),
            "时长分钟": int(duration),
            "状态": "已签收",
            "签收对象": f"传承评估 EVAL-{evaluation_id:04d}",
            "关联评估ID": evaluation_id,
            "签收日期": _today(),
            "存储位置": f"/records/{recording_no}.wav",
        }
        store.aux_rows(RECORDING).append(recording)
    else:
        # 已存在的原始采证不覆盖录音编号和来源，只补签收关系。
        recording["状态"] = "已签收"
        recording["签收对象"] = f"传承评估 EVAL-{evaluation_id:04d}"
        recording["关联评估ID"] = evaluation_id
        recording["签收日期"] = _today()
        recording.setdefault("来源", source)

    receipt["状态"] = "已交付"

    evidence = _latest(
        EVIDENCE, 评估ID=evaluation_id, 回执ID=receipt_id, 录音编号=recording_no)
    if evidence is None:
        evidence = {
            "id": _next_id(EVIDENCE),
            "评估ID": evaluation_id,
            "回执ID": receipt_id,
            "采证批次": receipt["采证批次"],
            "录音编号": recording_no,
            "来源": recording["来源"],
            "签收日期": _today(),
            "状态": "已签收",
        }
        store.aux_rows(EVIDENCE).append(evidence)

    return {
        "ok": True,
        "message": (
            f"评估 EVAL-{evaluation_id:04d} 已签收批次 {receipt['采证批次']} 的原始采证，"
            f"录音编号 {recording_no}，来源「{recording['来源']}」"
        ),
        "evidence": evidence,
        "recording": recording,
        "receipt": receipt,
    }


def evaluation_evidence(evaluation_id: int) -> list[dict[str, Any]]:
    """评估已交付证据：回执失效的记录不得再算作已交付。"""
    ensure_scenario()
    visible: list[dict[str, Any]] = []
    for evidence in _all(EVIDENCE, 评估ID=evaluation_id):
        receipt = store.aux_find(RECEIPT, int(evidence["回执ID"]))
        if _receipt_valid(receipt):
            visible.append(dict(evidence))
    return visible


def restore_recording(
    recording_no: str,
    *,
    evaluation_id: int | None = None,
) -> dict[str, Any]:
    """按原编号还原已签收的录音，保留录音编号和来源（等级变更不影响原始采证）。"""
    ensure_scenario()
    recording = next(
        (row for row in store.aux_rows(RECORDING) if row.get("录音编号") == recording_no),
        None,
    )
    if recording is None:
        return {"ok": False, "message": f"录音编号 {recording_no} 不存在，无法按原编号还原"}
    if not recording.get("来源"):
        return {"ok": False, "message": f"录音 {recording_no} 缺少来源，不能还原为有效证据"}

    target_evaluation = evaluation_id or recording.get("关联评估ID")
    if target_evaluation:
        evaluation = store.find("evaluation", int(target_evaluation))
        if evaluation is None:
            return {"ok": False, "message": f"评估报告 {target_evaluation} 不存在"}
        evidence = _latest(
            EVIDENCE, 评估ID=int(target_evaluation), 录音编号=recording_no)
        if evidence is None:
            evidence = {
                "id": _next_id(EVIDENCE),
                "评估ID": int(target_evaluation),
                "回执ID": recording.get("回执ID"),
                "采证批次": recording.get("采证批次"),
                "录音编号": recording_no,
                "来源": recording["来源"],
                "签收日期": recording.get("签收日期") or _today(),
                "状态": "已还原",
            }
            store.aux_rows(EVIDENCE).append(evidence)
        recording["关联评估ID"] = int(target_evaluation)
        recording["状态"] = "已签收"

    return {
        "ok": True,
        "message": (
            f"已按原编号 {recording_no} 还原录音，来源「{recording['来源']}」保持不变"
        ),
        "recording": recording,
    }


# ── 评估：获准批次与正式评分 ────────────────────────────────────

def approved_batches(evaluation_id: int) -> list[dict[str, Any]]:
    """评估可用的获准采证批次：复核已通过、回执未失效、且证据已签收。"""
    ensure_scenario()
    batches: list[dict[str, Any]] = []
    for receipt in store.aux_rows(RECEIPT):
        review = store.aux_find(REVIEW, int(receipt["复核件ID"]))
        if not _review_approved(review) or not _receipt_valid(receipt):
            continue
        if receipt.get("关联评估ID") and int(receipt["关联评估ID"]) != evaluation_id:
            continue
        evidence = _all(EVIDENCE, 评估ID=evaluation_id, 回执ID=receipt["id"])
        if not evidence:
            continue
        batches.append({
            "采证批次": receipt["采证批次"],
            "回执编号": receipt["回执编号"],
            "回执状态": receipt["状态"],
            "技艺门类": receipt["技艺门类"],
            "复核事项": receipt["复核事项"],
            "濒危等级": receipt.get("濒危等级"),
            "录音编号列表": [row.get("录音编号") for row in evidence],
            "可用": True,
        })
    return batches


def record_score(
    evaluation_id: int,
    *,
    score: str,
    used_batch: str,
    reviewer: str = "评估员",
    note: str = "",
) -> dict[str, Any]:
    """正式评分必须说明实际采用的获准采证批次，且批次范围要与评估一致。"""
    ensure_scenario()
    evaluation = store.find("evaluation", evaluation_id)
    if evaluation is None:
        return {"ok": False, "message": f"评估报告 {evaluation_id} 不存在"}
    if not str(score or "").strip():
        return {"ok": False, "message": "正式评分必须填写评分结果"}
    if not str(used_batch or "").strip():
        return {"ok": False, "message": "正式评分必须说明实际采用的采证批次"}

    receipt = next(
        (row for row in store.aux_rows(RECEIPT)
         if used_batch in {row.get("回执编号"), row.get("采证批次")}),
        None,
    )
    if receipt is None:
        return {"ok": False, "message": f"采证批次 {used_batch} 不存在"}
    review = store.aux_find(REVIEW, int(receipt["复核件ID"]))
    if not _review_approved(review):
        return {"ok": False, "message": f"批次 {used_batch} 未获复核通过，不能用于正式评分"}
    if not _receipt_valid(receipt):
        return {"ok": False, "message": f"批次 {used_batch} 已失效，不能作为已交付证据"}
    if receipt.get("关联评估ID") and int(receipt["关联评估ID"]) != evaluation_id:
        return {"ok": False, "message": f"批次 {used_batch} 不属于该评估"}

    category_id = evaluation.get("门类ID")
    if category_id and int(category_id) != int(receipt["技艺门类ID"]):
        return {
            "ok": False,
            "message": f"批次仅限「{receipt['技艺门类']}」，与评估门类「{evaluation.get('门类名称')}」不一致",
        }
    if evaluation.get("复核事项") and evaluation["复核事项"] != receipt.get("复核事项"):
        return {
            "ok": False,
            "message": (
                f"批次仅限复核事项「{receipt['复核事项']}」，"
                f"与评估事项「{evaluation['复核事项']}」不一致"
            ),
        }
    if not _all(EVIDENCE, 评估ID=evaluation_id, 回执ID=receipt["id"]):
        return {"ok": False, "message": f"批次 {used_batch} 尚未签收原始采证，不能作为评分依据"}

    evaluation["评分结果"] = score
    evaluation["采用采证批次"] = receipt["采证批次"]
    evaluation["评分说明"] = note or f"采用获准采证批次 {receipt['采证批次']}"
    evaluation["评分人"] = reviewer
    evaluation["评分日期"] = _today()
    evaluation["pending"] = True
    return {
        "ok": True,
        "message": (
            f"评估 EVAL-{evaluation_id:04d} 已按采证批次 {receipt['采证批次']} 记录评分 {score}"
        ),
        "evaluation": evaluation,
        "used_batch": receipt["采证批次"],
    }
