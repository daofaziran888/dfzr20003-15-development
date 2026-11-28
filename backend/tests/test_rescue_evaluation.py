"""抢救转评估测试：待复核状态、暂行采证回执、周五预约、证据效力与评分批次。"""
from __future__ import annotations

import copy

import pytest

from app.seed import SCENARIO_FRIDAY
from app.services import rescue_evaluation as re
from app.store import store


@pytest.fixture(autouse=True)
def fresh_scenario():
    """每个用例都从场景种子重新开始，避免辅助台账互相污染。"""
    saved = {
        name: copy.deepcopy(store.rows(name))
        for name in ("emer_rescue", "evaluation", "artisan", "craft_category")
    }
    store._aux = {}
    yield
    for name, rows in saved.items():
        store._tables[name] = rows
    store._aux = {}


def _approved_receipt_for(rescue_id: int) -> dict:
    review = re._latest(re.REVIEW, 抢救申请ID=rescue_id)
    assert review is not None
    if review.get("状态") != "已复核":
        result = re.decide_review(int(review["id"]), approved=True)
        assert result["ok"] is True
    receipt = re._latest(re.RECEIPT, 抢救申请ID=rescue_id)
    assert receipt is not None
    return receipt


class TestPendingReviewState:
    def test_duplicate_pending_review_is_rejected(self):
        re.ensure_scenario()
        result = re.open_review(5, proposed_level="极度濒危")
        assert result["ok"] is False
        assert "待复核" in result["message"]

    def test_transfer_creates_pending_review_without_receipt(self):
        re.ensure_scenario()
        seeded = re._latest(re.REVIEW, 抢救申请ID=5)
        re.decide_review(int(seeded["id"]), approved=True)

        result = re.open_review(5, proposed_level="极度濒危")
        assert result["ok"] is True
        assert result["review"]["状态"] == "待复核"
        # 待复核只产生复核件，不会提前发出新的暂行采证回执。
        receipts = re._all(re.RECEIPT, 抢救申请ID=5)
        assert len(receipts) == 1

        rescue = store.find("emer_rescue", 5)
        assert rescue["status"] == "待复核"
        assert rescue["pending"] is True

    def test_receipt_issued_only_after_approval(self):
        re.ensure_scenario()
        review = re._latest(re.REVIEW, 抢救申请ID=5)
        assert review["状态"] == "待复核"

        result = re.decide_review(int(review["id"]), approved=True)
        assert result["ok"] is True
        receipt = result["receipt"]
        assert receipt["状态"] == "已发出"
        assert receipt["采证批次"] == receipt["回执编号"]
        assert receipt["技艺门类"] == "竹编技艺"
        assert receipt["复核事项"] == "紧急口述是否在下次评估前采证"

    def test_rejected_review_issues_no_receipt(self):
        re.ensure_scenario()
        review = re._latest(re.REVIEW, 抢救申请ID=5)
        result = re.decide_review(int(review["id"]), approved=False)
        assert result["ok"] is True
        assert result["receipt"] is None
        assert re._latest(re.RECEIPT, 抢救申请ID=5) is None


class TestFridayBooking:
    def test_both_applications_eligible_before_pair_booking(self):
        re.ensure_scenario()
        _approved_receipt_for(5)
        matters = re.friday_matters()["matters"]
        assert [m["申请方"] for m in matters] == ["抢救组", "评估员"]
        assert all(m["符合暂行采证要求"] for m in matters), matters
        # 第二项等级更高，但等级不改变访谈名额。
        assert matters[1]["濒危等级"] == "极度濒危"

    def test_one_slot_rescue_team_wins_evaluator_waitlisted(self):
        re.ensure_scenario()
        _approved_receipt_for(5)

        result = re.book_friday_pair()
        assert result["ok"] is True
        assert result["capacity"] == 1
        assert result["interview_receipt_holder"] == "抢救组"
        assert result["interview_receipt_no"]
        assert result["waitlisted"] == "评估员"
        assert result["reschedule_date"] == "2026-12-11"

        bookings = {row["申请方"]: row for row in re.list_bookings(SCENARIO_FRIDAY)}
        assert bookings["抢救组"]["状态"] == "已确认"
        assert bookings["抢救组"]["访谈回执号"] == result["interview_receipt_no"]
        assert bookings["评估员"]["状态"] == "候补"
        assert bookings["评估员"]["访谈回执号"] is None
        assert bookings["评估员"]["候补顺位"] == 1
        assert bookings["评估员"]["可续办日期"] == "2026-12-11"

    def test_booking_rejects_non_friday_or_wrong_duration(self):
        re.ensure_scenario()
        receipt = _approved_receipt_for(5)
        not_friday = re.book_interview(
            int(receipt["id"]), requester="评估员", interview_date="2026-12-03")
        assert not_friday["ok"] is False
        assert "不是周五" in not_friday["message"]

        long_session = re.book_interview(
            int(receipt["id"]), requester="评估员", duration=120)
        assert long_session["ok"] is False
        assert "一小时" in long_session["message"]


class TestReceiptScope:
    def test_receipt_limited_to_category_and_matter(self):
        re.ensure_scenario()
        receipt = _approved_receipt_for(5)
        wrong_category = re.book_interview(
            int(receipt["id"]), requester="评估员", category="木雕技艺")
        assert wrong_category["ok"] is False
        assert "只用于" in wrong_category["message"]

        wrong_matter = re.book_interview(
            int(receipt["id"]), requester="评估员", matter="其他复核事项")
        assert wrong_matter["ok"] is False
        assert "复核事项" in wrong_matter["message"]

    def test_delivery_rejects_category_outside_receipt(self):
        re.ensure_scenario()
        receipt = _approved_receipt_for(5)
        store.find("evaluation", 4)["门类ID"] = 1
        store.find("evaluation", 4)["门类名称"] = "其他门类"
        result = re.deliver_evidence(
            4, receipt_id=int(receipt["id"]),
            recording_no="REC-20261204-02", source="抢救组现场采录")
        assert result["ok"] is False
        assert "仅限" in result["message"]


class TestWithdrawalAndEvidence:
    def test_withdrawn_unissued_receipt_is_not_evidence(self):
        re.ensure_scenario()
        receipt = _approved_receipt_for(5)
        # 尚未交付的回执在撤回后失效。
        withdraw = re.withdraw_application(5, reason="评估计划调整")
        assert withdraw["ok"] is True
        assert receipt["回执编号"] in withdraw["invalidated_receipts"]
        assert receipt["状态"] == "已失效"

        delivered = re.deliver_evidence(
            4, receipt_id=int(receipt["id"]),
            recording_no="REC-20261204-02", source="抢救组现场采录")
        assert delivered["ok"] is False
        valid_ids = {row["回执ID"] for row in re.evaluation_evidence(4)}
        assert int(receipt["id"]) not in valid_ids
        assert 1 in valid_ids

    def test_delivered_evidence_survives_withdrawal_and_level_change(self):
        re.ensure_scenario()
        receipt = _approved_receipt_for(5)
        delivered = re.deliver_evidence(
            4, receipt_id=int(receipt["id"]),
            recording_no="REC-20261204-02", source="抢救组现场采录·第二项")
        assert delivered["ok"] is True

        # 等级随后被更正为较低一级，不影响已签收的原始采证。
        review = re._latest(re.REVIEW, 抢救申请ID=5)
        review["状态"] = "待复核"
        corrected = re.decide_review(
            int(review["id"]), approved=True, approved_level="濒危")
        assert corrected["ok"] is True
        assert store.find("emer_rescue", 5)["濒危等级"] == "濒危"

        evidence = re.evaluation_evidence(4)
        assert any(row["录音编号"] == "REC-20261204-02" for row in evidence)

        restore = re.restore_recording("REC-20261204-02")
        assert restore["ok"] is True
        assert restore["recording"]["录音编号"] == "REC-20261204-02"
        assert restore["recording"]["来源"] == "抢救组现场采录·第二项"

        withdraw = re.withdraw_application(5, reason="重复申请")
        assert withdraw["ok"] is True
        assert withdraw["preserved_receipts"]
        assert any(
            row["录音编号"] == "REC-20261204-02" for row in re.evaluation_evidence(4)
        )

    def test_restore_rejects_unknown_recording_number(self):
        re.ensure_scenario()
        result = re.restore_recording("REC-NOT-EXIST")
        assert result["ok"] is False
        assert "不存在" in result["message"]


class TestEvaluationScoreBatch:
    def test_score_requires_and_records_used_batch(self):
        re.ensure_scenario()
        batches = re.approved_batches(4)
        assert [row["采证批次"] for row in batches] == ["PEC-2026-0001"]

        missing_batch = re.record_score(4, score="86", used_batch="")
        assert missing_batch["ok"] is False
        assert "采证批次" in missing_batch["message"]

        result = re.record_score(4, score="86", used_batch="PEC-2026-0001")
        assert result["ok"] is True
        assert store.find("evaluation", 4)["评分结果"] == "86"
        assert store.find("evaluation", 4)["采用采证批次"] == "PEC-2026-0001"

    def test_score_rejects_unapproved_or_foreign_batch(self):
        re.ensure_scenario()
        unknown = re.record_score(4, score="86", used_batch="PEC-9999-9999")
        assert unknown["ok"] is False
        assert "不存在" in unknown["message"]

        review = re._latest(re.REVIEW, 抢救申请ID=5)
        approved = re.decide_review(int(review["id"]), approved=True)
        receipt = approved["receipt"]
        review["状态"] = "已驳回"
        rejected_batch = re.record_score(4, score="86", used_batch=receipt["采证批次"])
        assert rejected_batch["ok"] is False
        assert "未获复核通过" in rejected_batch["message"]
