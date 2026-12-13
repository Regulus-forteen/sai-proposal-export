# -*- coding: utf-8 -*-
"""导出记录：写库 + 标准日志。"""
from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.models import SaiExportLog, SaiProposal

logger = logging.getLogger("sai.export")


def record_export(session: Session, proposal: SaiProposal, fmt: str, actor: str,
                  amount_mismatch: bool = False) -> SaiExportLog:
    entry = SaiExportLog(
        proposal_id=proposal.id,
        proposal_no=proposal.proposal_no,
        fmt=fmt,
        actor=actor,
        amount_mismatch=amount_mismatch,
    )
    session.add(entry)
    session.flush()
    logger.info(
        "sai_export proposal_id=%s proposal_no=%s fmt=%s actor=%s amount_mismatch=%s",
        proposal.id, proposal.proposal_no, fmt, actor, amount_mismatch,
    )
    return entry
