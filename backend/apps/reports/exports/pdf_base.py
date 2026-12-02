# AttendSure Backend - Shared ReportLab PDF Layout, Header & Signatory Helpers
# File: D:\AttendSure_V3\backend\apps\reports\exports\pdf_base.py

from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from xml.sax.saxutils import escape as xml_escape

from django.conf import settings
from django.http import HttpResponse
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (
    Image as RLImage,
    KeepTogether,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
NAVY_HEX = "#004B87"
SLATE_BG_HEX = "#F1F5F9"
BORDER_HEX = "#CBD5E1"

_XML_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_STRIPE_BG_HEX = "#F8FAFC"
_DANGER_HEX = "#B91C1C"
_DANGER_BG_HEX = "#FEF2F2"
_WARNING_HEX = "#B45309"
_WARNING_BG_HEX = "#FFFBEB"
_SUCCESS_HEX = "#047857"
_SUCCESS_BG_HEX = "#ECFDF5"
_INFO_HEX = "#0369A1"


def safe_download_filename(raw_name: str, ext: str) -> str:
    clean = SAFE_FILENAME_RE.sub("_", str(raw_name or "AttendSure_Report")).strip("._-")
    clean = clean[:96] or "AttendSure_Report"
    ext_clean = re.sub(r"[^a-z0-9]+", "", str(ext or "").lower())
    return f"{clean}.{ext_clean}" if ext_clean else clean


def build_file_response(data: bytes | str, content_type: str, filename: str) -> HttpResponse:
    resp = HttpResponse(data, content_type=content_type)
    resp["Content-Disposition"] = f'attachment; filename="{filename}"'
    resp["X-Content-Type-Options"] = "nosniff"
    resp["Cache-Control"] = "no-store"
    return resp


def _resolve_local_logo_path(logo_url_or_path: str | None) -> Path | None:
    """Safely resolve a school logo inside MEDIA_ROOT (blocks path traversal / external URLs)."""
    if not logo_url_or_path or not isinstance(logo_url_or_path, str):
        return None
    raw = logo_url_or_path.strip()
    if not raw or raw.startswith("data:"):
        return None

    media_root = Path(settings.MEDIA_ROOT).resolve()
    media_url = str(getattr(settings, "MEDIA_URL", "/media/") or "/media/").strip()

    rel_part = raw
    if raw.startswith(("http://", "https://")):
        parsed = urlparse(raw)
        rel_part = parsed.path or ""

    if rel_part.startswith(media_url):
        rel_part = rel_part[len(media_url) :]
    elif rel_part.startswith("/media/"):
        rel_part = rel_part[len("/media/") :]
    rel_part = rel_part.lstrip("/\\")
    if not rel_part or ".." in rel_part:
        return None

    candidate = (media_root / rel_part).resolve()
    try:
        candidate.relative_to(media_root)
    except ValueError:
        return None
    if candidate.is_file() and candidate.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
        return candidate
    return None


def _make_pdf_styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "republic": ParagraphStyle(
            "Republic",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.5,
            leading=10.5,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#1E293B"),
        ),
        "deped": ParagraphStyle(
            "DepEd",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=12,
            leading=14,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#004B87"),
        ),
        "meta_center": ParagraphStyle(
            "MetaCenter",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8,
            leading=10,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#334155"),
        ),
        "school_name": ParagraphStyle(
            "SchoolName",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=10,
            leading=12.5,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#0F172A"),
        ),
        "doc_title": ParagraphStyle(
            "DocTitle",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=10.5,
            leading=13,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#FFFFFF"),
        ),
        "section_heading": ParagraphStyle(
            "SectionHeading",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=9,
            leading=11.5,
            alignment=TA_LEFT,
            textColor=colors.HexColor("#004B87"),
        ),
        "cell": ParagraphStyle(
            "Cell",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=7.6,
            leading=9.5,
            alignment=TA_LEFT,
            textColor=colors.HexColor("#0F172A"),
        ),
        "cell_bold": ParagraphStyle(
            "CellBold",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=7.6,
            leading=9.5,
            alignment=TA_LEFT,
            textColor=colors.HexColor("#0F172A"),
        ),
        "cell_center": ParagraphStyle(
            "CellCenter",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=7.6,
            leading=9.5,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#0F172A"),
        ),
        "th": ParagraphStyle(
            "TH",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=7.5,
            leading=9.2,
            alignment=TA_LEFT,
            textColor=colors.white,
        ),
        "th_center": ParagraphStyle(
            "THCenter",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=7.5,
            leading=9.2,
            alignment=TA_CENTER,
            textColor=colors.white,
        ),
        "foot": ParagraphStyle(
            "Foot",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=7.2,
            leading=9,
            alignment=TA_RIGHT,
            textColor=colors.HexColor("#475569"),
        ),
    }


def _p(text: Any, style: ParagraphStyle) -> Paragraph:
    return Paragraph(xml_escape(str(text if text is not None else "")), style)


def _append_deped_header(
    story: list[Any],
    styles: dict[str, ParagraphStyle],
    school: dict[str, Any],
    doc_title: str,
    subtitle: str,
    content_width: float,
) -> None:
    logo_path = (
        _resolve_local_logo_path(school.get("school_logo"))
        or _resolve_local_logo_path(school.get("left_logo"))
    )
    right_logo_path = _resolve_local_logo_path(school.get("right_logo"))

    def _make_logo(path: Path | None):
        if not path:
            return ""
        try:
            img = RLImage(str(path))
            img._restrictSize(0.68 * inch, 0.68 * inch)
            return img
        except Exception:
            return ""

    center_lines = [
        _p("Republic of the Philippines", styles["republic"]),
        _p("Department of Education", styles["deped"]),
    ]
    region_div = " • ".join(
        p
        for p in (
            str(school.get("region") or "").strip(),
            str(school.get("division") or "").strip(),
        )
        if p
    )
    if region_div:
        center_lines.append(_p(region_div, styles["meta_center"]))
    school_name = str(school.get("school_name") or "DepEd Public High School").strip()
    center_lines.append(_p(school_name, styles["school_name"]))

    id_sy = " | ".join(
        p
        for p in (
            f"School ID: {school.get('school_id')}" if school.get("school_id") else "",
            subtitle,
        )
        if p
    )
    if id_sy:
        center_lines.append(_p(id_sy, styles["meta_center"]))

    side_w = 0.85 * inch
    header_table = Table(
        [[_make_logo(logo_path), center_lines, _make_logo(right_logo_path)]],
        colWidths=[side_w, content_width - (2 * side_w), side_w],
    )
    header_table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (0, 0), (0, 0), "LEFT"),
                ("ALIGN", (2, 0), (2, 0), "RIGHT"),
                ("LEFTPADDING", (0, 0), (-1, -1), 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(header_table)

    banner = Table([[_p(doc_title, styles["doc_title"])]], colWidths=[content_width])
    banner.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(NAVY_HEX)),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(banner)
    story.append(Spacer(1, 8))


def _append_signatory_block(
    story: list[Any],
    styles: dict[str, ParagraphStyle],
    signatories: dict[str, Any],
    generated_at: str,
    reference_code: str,
    content_width: float,
) -> None:
    prep_name = str(signatories.get("prepared_by_name") or "").strip() or "______________________________"
    prep_title = str(signatories.get("prepared_by_title") or "Homeroom Adviser").strip()
    app_name = str(signatories.get("approved_by_name") or "").strip() or "______________________________"
    app_title = str(signatories.get("approved_by_title") or "School Principal").strip()

    sig_table = Table(
        [
            [_p("Prepared / Verified by:", styles["cell"]), _p("Noted / Approved by:", styles["cell"])],
            [Spacer(1, 18), Spacer(1, 18)],
            [
                _p(prep_name.upper() if "_" not in prep_name else prep_name, styles["cell_bold"]),
                _p(app_name.upper() if "_" not in app_name else app_name, styles["cell_bold"]),
            ],
            [_p(prep_title, styles["cell"]), _p(app_title, styles["cell"])],
        ],
        colWidths=[content_width * 0.5, content_width * 0.5],
    )
    sig_table.setStyle(
        TableStyle(
            [
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    story.append(Spacer(1, 12))
    story.append(sig_table)
    story.append(Spacer(1, 8))
    foot_txt = f"Date Printed: {generated_at}"
    if reference_code:
        foot_txt += f"  |  Ref: {reference_code}"
    story.append(_p(foot_txt, styles["foot"]))


def _safe_pdf_text(text: Any) -> str:
    """Strip unsafe XML control bytes and escape XML/HTML characters for ReportLab Paragraph."""
    cleaned = _XML_CTRL_RE.sub("", str(text if text is not None else ""))
    return xml_escape(cleaned)


def _p_safe(text: Any, style: ParagraphStyle) -> Paragraph:
    return Paragraph(_safe_pdf_text(text), style)


def _p_safe_colored_bold(text: Any, style: ParagraphStyle, hex_color: str) -> Paragraph:
    return Paragraph(f'<font color="{hex_color}"><b>{_safe_pdf_text(text)}</b></font>', style)


def _p_safe_two_lines(primary: Any, secondary: Any, style: ParagraphStyle) -> Paragraph:
    p1 = _safe_pdf_text(primary)
    p2 = _safe_pdf_text(secondary)
    if p2:
        return Paragraph(f'<b>{p1}</b><br/><font size="6.7" color="#475569">{p2}</font>', style)
    return Paragraph(f"<b>{p1}</b>", style)


class _NumberedCanvas(rl_canvas.Canvas):
    """ReportLab canvas subclass that stamps footer text and 'Page X of Y' on every page."""

    def __init__(self, *args, footer_left: str = "", **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict[str, Any]] = []
        self._footer_left = _XML_CTRL_RE.sub("", str(footer_left or "")).strip()

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total_pages = max(1, len(self._saved_page_states))
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_page_footer(total_pages)
            super().showPage()
        super().save()

    def _draw_page_footer(self, total_pages: int) -> None:
        page_width, _ = self._pagesize
        margin_x = 0.4 * inch
        self.saveState()
        self.setStrokeColor(colors.HexColor(BORDER_HEX))
        self.setLineWidth(0.5)
        self.line(margin_x, 0.42 * inch, page_width - margin_x, 0.42 * inch)
        self.setFont("Helvetica", 7.2)
        self.setFillColor(colors.HexColor("#475569"))
        if self._footer_left:
            self.drawString(margin_x, 0.27 * inch, self._footer_left[:120])
        self.drawRightString(
            page_width - margin_x,
            0.27 * inch,
            f"Page {self._pageNumber} of {total_pages}",
        )
        self.restoreState()


def _school_header_subtitle(school: dict[str, Any]) -> str:
    parts = [
        str(school.get("district") or "").strip(),
        str(school.get("school_address") or "").strip(),
    ]
    return " • ".join(p for p in parts if p)


def _append_report_signatory_block(
    story: list[Any],
    styles: dict[str, ParagraphStyle],
    signatories: dict[str, Any],
    content_width: float,
) -> None:
    prep_name = str(signatories.get("prepared_by_name") or "").strip()
    prep_title = str(signatories.get("prepared_by_title") or "Teacher / Adviser").strip()
    app_name = str(signatories.get("approved_by_name") or "").strip()
    app_title = str(signatories.get("approved_by_title") or "School Principal").strip()

    prep_display = prep_name.upper() if prep_name else "______________________________"
    app_display = app_name.upper() if app_name else "______________________________"

    sig_table = Table(
        [
            [_p_safe("Prepared by:", styles["cell"]), _p_safe("Noted by:", styles["cell"])],
            [Spacer(1, 20), Spacer(1, 20)],
            [
                _p_safe(prep_display, styles["cell_bold"]),
                _p_safe(app_display, styles["cell_bold"]),
            ],
            [_p_safe(prep_title, styles["cell"]), _p_safe(app_title, styles["cell"])],
        ],
        colWidths=[content_width * 0.5, content_width * 0.5],
    )
    sig_table.setStyle(
        TableStyle(
            [
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ("LINEABOVE", (0, 2), (0, 2), 0.5, colors.HexColor("#94A3B8")),
                ("LINEABOVE", (1, 2), (1, 2), 0.5, colors.HexColor("#94A3B8")),
            ]
        )
    )
    story.append(KeepTogether([Spacer(1, 14), sig_table]))
