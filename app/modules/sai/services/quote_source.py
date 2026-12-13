# -*- coding: utf-8 -*-
"""第 7 章报价表取数，以及与报价单导出的金额来源比对。

关键点：报价单导出和方案书第 7 章必须用同一个取数与求和函数，不允许各算一遍。
两边都调 load_quote_rows() + sum_calc()，再 compare_amount_sources() 交叉校验。
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import SaiProposal, SaiQuote, SaiQuoteCalc


@dataclass(frozen=True)
class QuoteRow:
    item_name: str
    amount_cents: int
    sort_order: int


@dataclass(frozen=True)
class QuoteTotals:
    quote_no: str
    rows: tuple[QuoteRow, ...]
    total_cents: int


class AmountSourceMismatch(ValueError):
    """两处金额来源不一致。属于数据缺陷，不应静默吞掉。"""


def load_quote_rows(session: Session, quote_id: str) -> list[QuoteRow]:
    stmt = (select(SaiQuoteCalc)
            .where(SaiQuoteCalc.quote_id == quote_id)
            .order_by(SaiQuoteCalc.sort_order, SaiQuoteCalc.id))
    return [
        QuoteRow(item_name=c.item_name, amount_cents=int(c.amount_cents), sort_order=int(c.sort_order))
        for c in session.execute(stmt).scalars().all()
    ]


def sum_calc(rows: list[QuoteRow]) -> int:
    """唯一的求和实现：任何地方要报价合计都必须调它。"""
    return sum(r.amount_cents for r in rows)


def quote_export_totals(session: Session, quote_id: str) -> QuoteTotals:
    """报价单自身导出时用的取数入口。"""
    quote = session.get(SaiQuote, quote_id)
    quote_no = quote.quote_no if quote else ""
    rows = load_quote_rows(session, quote_id)
    return QuoteTotals(quote_no=quote_no, rows=tuple(rows), total_cents=sum_calc(rows))


def proposal_section7_totals(session: Session, proposal: SaiProposal) -> QuoteTotals:
    """方案书第 7 章（报价表）用的取数入口，与报价单导出同源。"""
    if not proposal.quote_id:
        return QuoteTotals(quote_no="", rows=(), total_cents=0)
    return quote_export_totals(session, proposal.quote_id)


def compare_amount_sources(left: QuoteTotals, right: QuoteTotals) -> bool:
    """比对两处合计。不一致抛 AmountSourceMismatch，由调用方决定记日志还是阻断。"""
    if left.total_cents != right.total_cents:
        raise AmountSourceMismatch(
            f"amount mismatch: {left.quote_no}={left.total_cents} vs {right.quote_no}={right.total_cents}")
    return True


def verify_against_quote_export(session: Session, proposal: SaiProposal) -> tuple[QuoteTotals, bool]:
    """方案书第 7 章 vs 报价单导出，返回 (合计, 是否一致)。"""
    section_totals = proposal_section7_totals(session, proposal)
    export_totals = quote_export_totals(session, proposal.quote_id) if proposal.quote_id else section_totals
    try:
        compare_amount_sources(section_totals, export_totals)
        return section_totals, True
    except AmountSourceMismatch:
        return section_totals, False
