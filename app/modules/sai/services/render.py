# -*- coding: utf-8 -*-
"""方案书渲染：docx（python-docx）与 pdf（reportlab）。

页脚统一写入 proposal_no 与导出时间。为便于机器解析，
页脚用纯 ASCII：``{proposal_no} | exported_at: {iso8601}``，
pdf 侧用 Helvetica 绘制，pypdf 可直接抽出文本。
"""
from __future__ import annotations

import io
from datetime import datetime
from typing import Iterable

from docx import Document
from docx.shared import Cm
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas as pdf_canvas

from app.models import SECTION_AI, SaiProposal, SaiSection
from app.modules.sai.services.quote_source import QuoteTotals

FOOTER_TEMPLATE = "{proposal_no} | exported_at: {exported_at}"
CN_FONT = "STSong-Light"


def footer_text(proposal_no: str, exported_at: datetime) -> str:
    return FOOTER_TEMPLATE.format(
        proposal_no=proposal_no,
        exported_at=exported_at.isoformat(timespec="seconds"),
    )


def _money(cents: int) -> str:
    return f"{cents / 100:.2f}"


# ---------------------------------------------------------------- docx

def render_docx(proposal: SaiProposal, sections: Iterable[SaiSection],
                totals: QuoteTotals, exported_at: datetime) -> bytes:
    doc = Document()
    doc.add_heading(proposal.title or proposal.proposal_no, level=1)
    doc.add_paragraph(f"方案书编号：{proposal.proposal_no}")

    for section in sections:
        doc.add_heading(section.title, level=2)
        if section.body:
            doc.add_paragraph(section.body)
        if section.kind == SECTION_AI and section.claims_needing_check:
            doc.add_paragraph(
                "本节断言已核实：" + "；".join(section.claims_checked or []) or "（无）")

    doc.add_heading("第 7 章 报价表", level=2)
    doc.add_paragraph(f"引用报价单：{totals.quote_no or '（未引用）'}")
    table = doc.add_table(rows=1, cols=2)
    table.style = "Table Grid"
    header = table.rows[0].cells
    header[0].text = "项目"
    header[1].text = "金额（元）"
    for row in totals.rows:
        cells = table.add_row().cells
        cells[0].text = row.item_name
        cells[1].text = _money(row.amount_cents)
    total_cells = table.add_row().cells
    total_cells[0].text = "合计"
    total_cells[1].text = _money(totals.total_cents)

    footer = doc.sections[0].footer
    footer.is_linked_to_previous = False
    paragraph = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
    paragraph.text = footer_text(proposal.proposal_no, exported_at)

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


# ---------------------------------------------------------------- pdf

def render_pdf(proposal: SaiProposal, sections: Iterable[SaiSection],
               totals: QuoteTotals, exported_at: datetime) -> bytes:
    pdfmetrics.registerFont(UnicodeCIDFont(CN_FONT))

    buffer = io.BytesIO()
    canvas = pdf_canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    left = 20 * mm
    right = 20 * mm
    footer = footer_text(proposal.proposal_no, exported_at)
    cursor = {"y": height - 25 * mm}

    def draw_footer() -> None:
        canvas.setFont("Helvetica", 8)
        canvas.drawString(left, 12 * mm, footer)

    def new_page() -> None:
        draw_footer()
        canvas.showPage()
        canvas.setFont(CN_FONT, 10)
        cursor["y"] = height - 25 * mm

    def write_line(text: str, size: int = 10, leading: float = 6.5 * mm,
                   font: str = CN_FONT) -> None:
        if cursor["y"] < 25 * mm:
            new_page()
        canvas.setFont(font, size)
        canvas.drawString(left, cursor["y"], text)
        cursor["y"] -= leading

    canvas.setFont(CN_FONT, 10)
    write_line(proposal.title or proposal.proposal_no, size=15, leading=9 * mm)
    write_line(f"方案书编号：{proposal.proposal_no}")
    write_line("")

    for section in sections:
        write_line(section.title, size=12, leading=7.5 * mm)
        body = (section.body or "").strip()
        for chunk in _wrap(body, 46):
            write_line(chunk)
        write_line("")

    write_line("第 7 章 报价表", size=12, leading=7.5 * mm)
    write_line(f"引用报价单：{totals.quote_no or '（未引用）'}")
    for row in totals.rows:
        write_line(f"  {row.item_name}：{_money(row.amount_cents)}")
    write_line(f"  合计：{_money(totals.total_cents)}")

    draw_footer()
    canvas.save()
    return buffer.getvalue()


def _wrap(text: str, width: int) -> list[str]:
    if not text:
        return []
    return [text[i:i + width] for i in range(0, len(text), width)]


RENDERERS = {"docx": render_docx, "pdf": render_pdf}
MEDIA_TYPES = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
}
