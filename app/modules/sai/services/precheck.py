# -*- coding: utf-8 -*-
"""导出前检查：四类原因代码，一次收集全部命中项（不早退、不静默）。

原因代码（与验收标准一致，顺序固定）：
    claims_unchecked      AI 章节里仍有未核实的断言
    human_section_missing 必填的人工章节正文为空
    quote_voided          引用的报价单不是 approved 或已作废
    benefit_unpublished   引用的会员权益不是 published
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import (
    BENEFIT_PUBLISHED,
    QUOTE_APPROVED,
    SECTION_AI,
    SECTION_HUMAN,
    SaiBenefit,
    SaiProposal,
    SaiQuote,
)

REASON_CLAIMS_UNCHECKED = "claims_unchecked"
REASON_HUMAN_SECTION_MISSING = "human_section_missing"
REASON_QUOTE_VOIDED = "quote_voided"
REASON_BENEFIT_UNPUBLISHED = "benefit_unpublished"

ORDERED_REASONS = (
    REASON_CLAIMS_UNCHECKED,
    REASON_HUMAN_SECTION_MISSING,
    REASON_QUOTE_VOIDED,
    REASON_BENEFIT_UNPUBLISHED,
)

CHECKLIST = {
    REASON_CLAIMS_UNCHECKED: "每个 AI 章节的 claims_needing_check 已全部核实",
    REASON_HUMAN_SECTION_MISSING: "必填人工章节已填写正文",
    REASON_QUOTE_VOIDED: "引用的报价单仍为 approved 且未作废",
    REASON_BENEFIT_UNPUBLISHED: "引用的会员权益仍为 published",
}


def unchecked_claims(proposal: SaiProposal) -> list[str]:
    """返回仍未核实的断言列表（跨章节合并，去重保序）。"""
    pending: list[str] = []
    for section in proposal.sections:
        if section.kind != SECTION_AI:
            continue
        claims = list(section.claims_needing_check or [])
        checked = set(section.claims_checked or [])
        for claim in claims:
            if claim not in checked and claim not in pending:
                pending.append(claim)
    return pending


def missing_human_sections(proposal: SaiProposal) -> list[str]:
    missing: list[str] = []
    for section in proposal.sections:
        if section.kind != SECTION_HUMAN or not section.is_required:
            continue
        if not (section.body or "").strip():
            missing.append(section.title)
    return missing


def quote_is_usable(session: Session, proposal: SaiProposal) -> bool:
    if not proposal.quote_id:
        return False
    quote = session.get(SaiQuote, proposal.quote_id)
    if quote is None:
        return False
    return quote.status == QUOTE_APPROVED and not quote.is_voided


def unpublished_benefits(session: Session, proposal: SaiProposal) -> list[str]:
    bad: list[str] = []
    for link in proposal.benefit_links:
        benefit = session.get(SaiBenefit, link.benefit_id)
        if benefit is None or benefit.status != BENEFIT_PUBLISHED:
            bad.append(benefit.code if benefit else link.benefit_id)
    return bad


def run_precheck(session: Session, proposal: SaiProposal) -> list[str]:
    """返回命中的原因代码列表，按 ORDERED_REASONS 顺序，去重。"""
    hits: set[str] = set()
    if unchecked_claims(proposal):
        hits.add(REASON_CLAIMS_UNCHECKED)
    if missing_human_sections(proposal):
        hits.add(REASON_HUMAN_SECTION_MISSING)
    if not quote_is_usable(session, proposal):
        hits.add(REASON_QUOTE_VOIDED)
    if unpublished_benefits(session, proposal):
        hits.add(REASON_BENEFIT_UNPUBLISHED)
    return [code for code in ORDERED_REASONS if code in hits]


def describe(reasons: list[str]) -> list[dict]:
    """把原因代码展开为可读清单，随 422 一起返回，便于前端定位。"""
    return [{"code": code, "requirement": CHECKLIST.get(code, "")} for code in reasons]
