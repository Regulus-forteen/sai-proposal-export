# -*- coding: utf-8 -*-
"""SOP 方案书（招商 AI）数据模型。

只保留本单验收需要的最小字段集；真实项目中这些表由其他工单建立，
本单按其约定字段对接，缺字段处用注释标出。
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def new_uuid() -> str:
    return str(uuid.uuid4())


# 方案书状态：draft / approved / rejected
STATUS_DRAFT = "draft"
STATUS_APPROVED = "approved"
STATUS_REJECTED = "rejected"

# 报价单状态
QUOTE_APPROVED = "approved"
QUOTE_VOIDED = "voided"
QUOTE_DRAFT = "draft"

# 会员权益状态
BENEFIT_PUBLISHED = "published"

# 章节类型
SECTION_AI = "ai"
SECTION_HUMAN = "human"


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                 server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                 server_default=func.now(), onupdate=func.now())


class SaiProposal(TimestampMixin, Base):
    __tablename__ = "sai_proposal"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    proposal_no: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=STATUS_DRAFT)
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    quote_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("sai_quote.id"),
                                                 nullable=True)
    org_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    site_id: Mapped[str | None] = mapped_column(String(36), nullable=True)

    sections: Mapped[list["SaiSection"]] = relationship(
        back_populates="proposal", cascade="all, delete-orphan", order_by="SaiSection.sort_order")
    benefit_links: Mapped[list["SaiProposalBenefit"]] = relationship(
        back_populates="proposal", cascade="all, delete-orphan")


class SaiSection(TimestampMixin, Base):
    """方案书章节。AI 生成的章节带 claims_needing_check（需人工核实的断言），
    人工章节要求填写正文。第 7 章为报价表，正文由 sai_quote_calc 渲染。"""

    __tablename__ = "sai_section"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    proposal_id: Mapped[str] = mapped_column(String(36), ForeignKey("sai_proposal.id"),
                                             nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)  # ai / human
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    claims_needing_check: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    claims_checked: Mapped[list] = mapped_column(JSON, nullable=False, default=list)

    proposal: Mapped[SaiProposal] = relationship(back_populates="sections")


class SaiQuote(TimestampMixin, Base):
    __tablename__ = "sai_quote"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    quote_no: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=QUOTE_DRAFT)
    is_voided: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="CNY")

    calcs: Mapped[list["SaiQuoteCalc"]] = relationship(
        back_populates="quote", cascade="all, delete-orphan", order_by="SaiQuoteCalc.sort_order")


class SaiQuoteCalc(TimestampMixin, Base):
    """报价单明细。金额一律以「分」存整数。"""

    __tablename__ = "sai_quote_calc"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    quote_id: Mapped[str] = mapped_column(String(36), ForeignKey("sai_quote.id"),
                                          nullable=False, index=True)
    item_name: Mapped[str] = mapped_column(String(120), nullable=False)
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    quote: Mapped[SaiQuote] = relationship(back_populates="calcs")


class SaiBenefit(TimestampMixin, Base):
    __tablename__ = "sai_benefit"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    code: Mapped[str] = mapped_column(String(48), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")


class SaiProposalBenefit(Base):
    __tablename__ = "sai_proposal_benefit"
    __table_args__ = (UniqueConstraint("proposal_id", "benefit_id", name="uq_proposal_benefit"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    proposal_id: Mapped[str] = mapped_column(String(36), ForeignKey("sai_proposal.id"),
                                             nullable=False, index=True)
    benefit_id: Mapped[str] = mapped_column(String(36), ForeignKey("sai_benefit.id"),
                                            nullable=False)

    proposal: Mapped[SaiProposal] = relationship(back_populates="benefit_links")


class SaiExportLog(TimestampMixin, Base):
    """导出记录。每次成功导出写一条，便于审计。"""

    __tablename__ = "sai_export_log"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    proposal_id: Mapped[str] = mapped_column(String(36), ForeignKey("sai_proposal.id"),
                                             nullable=False, index=True)
    proposal_no: Mapped[str] = mapped_column(String(32), nullable=False)
    fmt: Mapped[str] = mapped_column(String(8), nullable=False)
    actor: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    exported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                   server_default=func.now())
    amount_mismatch: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
