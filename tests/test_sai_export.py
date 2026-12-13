# -*- coding: utf-8 -*-
"""方案书导出接口的四条验收点。"""
from __future__ import annotations

import io
import re

from docx import Document
from pypdf import PdfReader

from app.models import SaiExportLog, SaiProposal
from app.modules.sai.services import precheck, quote_source

TIME_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")


def _export(client, proposal_id, fmt="pdf"):
    return client.post(f"/api/sai/proposals/{proposal_id}/export", params={"format": fmt})


# ---------- 验收标准 1：未审批方案书导出返回 409 REVIEW_REQUIRED ----------

def test_export_unapproved_returns_409(client, seed):
    pid = seed(status="draft")
    resp = _export(client, pid)
    assert resp.status_code == 409
    body = resp.json()["detail"]
    assert body["code"] == "REVIEW_REQUIRED"
    assert body["status"] == "draft"
    assert body["proposal_no"] == "P-2026-001"


def test_export_rejected_also_409(client, seed):
    pid = seed(status="rejected")
    resp = _export(client, pid)
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "REVIEW_REQUIRED"


def test_export_missing_proposal_404(client):
    resp = _export(client, "00000000-0000-0000-0000-000000000000")
    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "PROPOSAL_NOT_FOUND"


def test_export_approved_returns_file(client, seed):
    pid = seed()
    resp = _export(client, pid, "docx")
    assert resp.status_code == 200
    assert resp.content[:2] == b"PK"
    assert resp.headers["x-proposal-no"] == "P-2026-001"
    assert "attachment" in resp.headers["content-disposition"]


# ---------- 验收标准 2：报价单作废后 422，原因含 quote_voided ----------

def test_quote_voided_returns_422(client, seed):
    pid = seed(quote_voided=True)
    resp = _export(client, pid)
    assert resp.status_code == 422
    detail = resp.json()["detail"]
    assert detail["code"] == "PRECHECK_FAILED"
    assert "quote_voided" in detail["reasons"]


def test_quote_not_approved_returns_422(client, seed):
    pid = seed(quote_status="draft")
    resp = _export(client, pid)
    assert resp.status_code == 422
    assert "quote_voided" in resp.json()["detail"]["reasons"]


def test_claims_unchecked_returns_422(client, seed):
    pid = seed(claims_checked=False)
    resp = _export(client, pid)
    assert resp.status_code == 422
    assert "claims_unchecked" in resp.json()["detail"]["reasons"]


def test_human_section_missing_returns_422(client, seed):
    pid = seed(human_filled=False)
    resp = _export(client, pid)
    assert resp.status_code == 422
    assert "human_section_missing" in resp.json()["detail"]["reasons"]


def test_benefit_unpublished_returns_422(client, seed):
    pid = seed(benefit_status="draft")
    resp = _export(client, pid)
    assert resp.status_code == 422
    assert "benefit_unpublished" in resp.json()["detail"]["reasons"]


def test_multiple_reasons_all_listed(client, seed):
    pid = seed(claims_checked=False, human_filled=False, quote_voided=True,
               benefit_status="draft")
    resp = _export(client, pid)
    assert resp.status_code == 422
    detail = resp.json()["detail"]
    assert detail["reasons"] == [
        "claims_unchecked",
        "human_section_missing",
        "quote_voided",
        "benefit_unpublished",
    ]
    assert len(detail["checklist"]) == 4


def test_precheck_passes_when_all_ok(client, seed):
    pid = seed()
    assert _export(client, pid).status_code == 200


# ---------- 验收标准 4：PDF 页脚含 proposal_no 与导出时间 ----------

def test_pdf_footer_has_proposal_no_and_time(client, seed):
    pid = seed()
    resp = _export(client, pid, "pdf")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"

    reader = PdfReader(io.BytesIO(resp.content))
    assert reader.pages, "pdf 没有页面"
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "P-2026-001" in text
    assert TIME_RE.search(text), text[:500]


def test_docx_footer_has_proposal_no_and_time(client, seed):
    pid = seed()
    resp = _export(client, pid, "docx")
    assert resp.status_code == 200

    doc = Document(io.BytesIO(resp.content))
    footer_text = "\n".join(p.text for p in doc.sections[0].footer.paragraphs)
    assert "P-2026-001" in footer_text
    assert TIME_RE.search(footer_text), footer_text


# ---------- 导出日志与金额同源 ----------

def test_export_log_written(app, client, seed):
    pid = seed()
    assert _export(client, pid, "pdf").status_code == 200
    assert _export(client, pid, "docx").status_code == 200

    session = app.state.session_factory()
    try:
        logs = session.query(SaiExportLog).order_by(SaiExportLog.exported_at).all()
        assert len(logs) == 2
        assert {log.fmt for log in logs} == {"pdf", "docx"}
        assert all(log.proposal_no == "P-2026-001" for log in logs)
        assert all(log.amount_mismatch is False for log in logs)
    finally:
        session.close()


def test_amount_sources_are_same_origin(app, seed):
    pid = seed()
    session = app.state.session_factory()
    try:
        proposal = session.get(SaiProposal, pid)
        section = quote_source.proposal_section7_totals(session, proposal)
        exported = quote_source.quote_export_totals(session, proposal.quote_id)
        assert section.total_cents == 200000
        assert exported.total_cents == section.total_cents
        assert quote_source.compare_amount_sources(section, exported) is True
        assert [r.item_name for r in section.rows] == ["年度会籍费", "空间使用费"]
    finally:
        session.close()


def test_precheck_codes_are_stable():
    assert precheck.ORDERED_REASONS == (
        "claims_unchecked",
        "human_section_missing",
        "quote_voided",
        "benefit_unpublished",
    )
    assert set(precheck.CHECKLIST) == set(precheck.ORDERED_REASONS)
