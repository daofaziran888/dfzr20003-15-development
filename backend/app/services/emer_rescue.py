"""濒危抢救领域服务：在通用动作骨架上补“抢救转评估”流转。

通用骨架只负责状态落库；“抢救转评估”需要先建濒危等级复核件，
复核通过后由复核件签发暂行采证回执，因此这条流转交给 rescue_evaluation 流水线。
撤回申请同样要联动失效未发出的回执，避免被评估当成已交付证据。
"""
from __future__ import annotations

from typing import Any

from app.services import rescue_evaluation
from app.services.base import BaseModuleService


class EmerRescueService(BaseModuleService):
    MODULE = "emer_rescue"
    ENTITY = "抢救项目"
    OPERATION_TERM = "启动抢救"
    LIST_FIELDS = ["濒危等级", "抢救方案", "实施团队", "抢救周期", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["濒危等级", "抢救方案", "实施团队"]
    STATUS_ORDER = ["草稿", "待确认", "待复核", "已确认", "已撤回"]
    ACTION_RULES = {
        "启动抢救": "已确认",
        "提交确认": "待确认",
        "抢救转评估": "待复核",
        "撤回记录": "已撤回",
    }
    NEGATIVE_ACTIONS = []

    def run_action(
        self,
        entry_id: int,
        action: str,
        payload: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        entry = self.get_entry(entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if action == "抢救转评估":
            return self._transfer_to_evaluation(entry, payload or {})
        if action == "撤回记录":
            return self._withdraw(entry, payload or {})
        return super().run_action(entry_id, action, payload)

    def _transfer_to_evaluation(
        self, entry: dict[str, Any], payload: dict[str, Any],
    ) -> tuple[dict[str, Any] | None, str]:
        result = rescue_evaluation.open_review(
            int(entry["id"]),
            proposed_level=payload.get("proposed_level") or str(entry.get("濒危等级") or ""),
            review_matter=payload.get("review_matter"),
            reviewer=str(payload.get("reviewer") or entry.get("负责人") or "保护专员"),
            evaluation_id=payload.get("evaluation_id"),
        )
        if not result["ok"]:
            return None, result["message"]
        entry["status"] = "待复核"
        entry["pending"] = True
        review = result["review"]
        return entry, (
            f"{result['message']}；待复核事项：{review['复核事项']}，"
            f"复核通过后按门类「{review['技艺门类']}」签发暂行采证回执"
        )

    def _withdraw(
        self, entry: dict[str, Any], payload: dict[str, Any],
    ) -> tuple[dict[str, Any] | None, str]:
        result = rescue_evaluation.withdraw_application(
            int(entry["id"]), reason=str(payload.get("reason") or "抢救项目撤回记录"))
        if not result["ok"]:
            return None, result["message"]
        return entry, result["message"]
