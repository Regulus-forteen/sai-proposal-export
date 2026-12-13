# -*- coding: utf-8 -*-
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.main import create_app  # noqa: E402
from app.models import (  # noqa: E402
    BENEFIT_PUBLISHED,
    QUOTE_APPROVED,
    SECTION_AI,
    SECTION_HUMAN,
    STATUS_APPROVED,
    STATUS_DRAFT,
    SaiBenefit,
    SaiProposal,
    SaiProposalBenefit,
    SaiQuote,
    SaiQuoteCalc,
    SaiSection,
)


@pytest.fixture()
def app():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    yield create_app(engine)
    engine.dispose()


@pytest.fixture()
def client(app):
    return TestClient(app)


@pytest.fixture()
def seed(app):
    """构造一份方案书及关联数据，返回 proposal_id。

    可调参数直接对应四条导出前检查，便于逐条打靶。
    """

    factory = app.state.session_factory

    def _seed(
        status: str = STATUS_APPROVED,
        quote_status: str = QUOTE_APPROVED,
        quote_voided: bool = False,
        benefit_status: str = BENEFIT_PUBLISHED,
        human_filled: bool = True,
        claims_checked: bool = True,
        amount_cents: tuple[int, int] = (120000, 80000),
    ) -> str:
        session = factory()
        try:
            proposal = SaiProposal(proposal_no="P-2026-001", status=status,
                                   title="示例会员空间招商方案书")
            session.add(proposal)
            session.flush()

            quote = SaiQuote(quote_no="Q-2026-001", status=quote_status, is_voided=quote_voided)
            session.add(quote)
            session.flush()

            session.add_all([
                SaiQuoteCalc(quote_id=quote.id, item_name="年度会籍费",
                             amount_cents=amount_cents[0], sort_order=1),
                SaiQuoteCalc(quote_id=quote.id, item_name="空间使用费",
                             amount_cents=amount_cents[1], sort_order=2),
            ])
            proposal.quote_id = quote.id

            claims = ["临近地铁 3 号线", "可容纳 120 人"]
            session.add_all([
                SaiSection(proposal_id=proposal.id, kind=SECTION_AI, title="第 1 章 项目背景",
                           body="会员空间位于园区核心区，周边配套成熟。", sort_order=1,
                           claims_needing_check=claims,
                           claims_checked=claims if claims_checked else []),
                SaiSection(proposal_id=proposal.id, kind=SECTION_AI, title="第 2 章 空间方案",
                           body="提供独立办公区与共享会议区。", sort_order=2,
                           claims_needing_check=[], claims_checked=[]),
                SaiSection(proposal_id=proposal.id, kind=SECTION_HUMAN, title="第 6 章 服务承诺",
                           body="由专属管家按月回访。" if human_filled else "",
                           sort_order=6, is_required=True),
            ])

            benefit = SaiBenefit(code="priority_booking", name="优先预订权",
                                 status=benefit_status)
            session.add(benefit)
            session.flush()
            session.add(SaiProposalBenefit(proposal_id=proposal.id, benefit_id=benefit.id))

            session.commit()
            return proposal.id
        finally:
            session.close()

    return _seed


@pytest.fixture()
def sai_dir() -> Path:
    return ROOT / "app" / "modules" / "sai"
