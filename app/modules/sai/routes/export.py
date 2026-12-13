# -*- coding: utf-8 -*-
"""方案书导出接口。

POST /api/sai/proposals/{proposal_id}/export?format=docx|pdf

流程：
1. 取方案书，不存在 -> 404 PROPOSAL_NOT_FOUND
2. 前置状态检查 ensure_approved -> 非 approved 一律 409 REVIEW_REQUIRED（不进入渲染与取数）
3. 导出前四项检查 -> 任一不满足 422 PRECHECK_FAILED，附带全部原因代码
4. 第 7 章报价表取自已审批报价单，并与报价单导出做同源金额比对
5. 渲染 docx / pdf，页脚写入 proposal_no 与导出时间
6. 写导出日志
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.deps import get_db
from app.models import STATUS_APPROVED, SaiProposal
from app.modules.sai.services import export_log, precheck
from app.modules.sai.services import quote_source
from app.modules.sai.services import render as render_svc

router = APIRouter(prefix="/api/sai/proposals", tags=["sai"])

PROPOSAL_NOT_FOUND = "PROPOSAL_NOT_FOUND"
REVIEW_REQUIRED = "REVIEW_REQUIRED"
PRECHECK_FAILED = "PRECHECK_FAILED"


def load_proposal(db: Session, proposal_id: str) -> SaiProposal:
    proposal = db.get(SaiProposal, proposal_id)
    if proposal is None:
        raise HTTPException(
            status_code=404,
            detail={"code": PROPOSAL_NOT_FOUND, "proposal_id": proposal_id},
        )
    return proposal


def ensure_approved(proposal: SaiProposal) -> SaiProposal:
    """导出前置：方案书必须已复核通过。未通过一律 409，不泄露正文内容。"""
    if proposal.status != STATUS_APPROVED:
        raise HTTPException(
            status_code=409,
            detail={
                "code": REVIEW_REQUIRED,
                "status": proposal.status,
                "proposal_no": proposal.proposal_no,
            },
        )
    return proposal


@router.post("/{proposal_id}/export", response_class=Response)
def export_proposal(
    proposal_id: str,
    export_format: Literal["docx", "pdf"] = Query(default="pdf", alias="format"),
    db: Session = Depends(get_db),
) -> Response:
    proposal = ensure_approved(load_proposal(db, proposal_id))

    reasons = precheck.run_precheck(db, proposal)
    if reasons:
        raise HTTPException(
            status_code=422,
            detail={
                "code": PRECHECK_FAILED,
                "reasons": reasons,
                "checklist": precheck.describe(reasons),
            },
        )

    exported_at = datetime.now(timezone.utc).astimezone()
    totals, amount_matched = quote_source.verify_against_quote_export(db, proposal)

    renderer = render_svc.RENDERERS[export_format]
    payload = renderer(proposal, proposal.sections, totals, exported_at)

    export_log.record_export(db, proposal, export_format, actor="api",
                             amount_mismatch=not amount_matched)
    db.commit()

    filename = f"{proposal.proposal_no}.{export_format}"
    return Response(
        content=payload,
        media_type=render_svc.MEDIA_TYPES[export_format],
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Proposal-No": proposal.proposal_no,
        },
    )
