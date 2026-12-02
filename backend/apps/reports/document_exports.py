# AttendSure Backend - Official DepEd PDF, Excel (.xlsx) & CSV Document Exporters
# File: D:\AttendSure_V3\backend\apps\reports\document_exports.py

"""
Generates clean, official DepEd-styled PDF (ReportLab), Excel (.xlsx via OpenPyXL),
and UTF-8 BOM CSV downloads with strict formula sanitization, path-traversal safe
logo loading, and clean Content-Disposition headers.
"""

from __future__ import annotations

import csv
import io
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from django.conf import settings
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (
    Image as RLImage,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from xml.sax.saxutils import escape as xml_escape

from common.time_utils import format_datetime_12h
from .printables import sanitize_csv_cell

SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
NAVY_HEX = "#004B87"
SLATE_BG_HEX = "#F1F5F9"
BORDER_HEX = "#CBD5E1"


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


def render_csv_bytes(headers: list[str], rows: list[list[Any]]) -> bytes:
    """Build a UTF-8 BOM CSV byte payload with OWASP formula injection protection."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([sanitize_csv_cell(h) for h in headers])
    for row in rows:
        writer.writerow([sanitize_csv_cell(cell) for cell in row])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def render_xlsx_bytes(
    *,
    sheet_title: str,
    title: str,
    subtitle_lines: list[str],
    headers: list[str],
    rows: list[list[Any]],
    footer_row: list[Any] | None = None,
) -> bytes:
    """Build a clean, formatted OpenPyXL .xlsx workbook with sanitized cells."""
    wb = Workbook()
    ws = wb.active
    ws.title = re.sub(r"[\[\]\*\?/\\:]", "", sheet_title)[:31] or "Report"

    col_count = max(1, len(headers))
    navy_fill = PatternFill(start_color="004B87", end_color="004B87", fill_type="solid")
    sub_fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
    thin_side = Side(style="thin", color="CBD5E1")
    border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    current_row = 1
    ws.merge_cells(start_row=current_row, start_column=1, end_row=current_row, end_column=col_count)
    title_cell = ws.cell(row=current_row, column=1, value=sanitize_csv_cell(title))
    title_cell.font = Font(name="Calibri", size=13, bold=True, color="FFFFFF")
    title_cell.fill = navy_fill
    title_cell.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[current_row].height = 24
    current_row += 1

    for line in subtitle_lines:
        ws.merge_cells(start_row=current_row, start_column=1, end_row=current_row, end_column=col_count)
        sub_cell = ws.cell(row=current_row, column=1, value=sanitize_csv_cell(line))
        sub_cell.font = Font(name="Calibri", size=9.5, italic=True, color="334155")
        sub_cell.fill = sub_fill
        current_row += 1

    current_row += 1
    header_row_idx = current_row
    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=header_row_idx, column=col_idx, value=sanitize_csv_cell(header))
        cell.font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
        cell.fill = navy_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border
    ws.row_dimensions[header_row_idx].height = 22
    current_row += 1

    for row_vals in rows:
        for col_idx, val in enumerate(row_vals, start=1):
            clean_val = val if isinstance(val, (int, float)) else sanitize_csv_cell(val)
            cell = ws.cell(row=current_row, column=col_idx, value=clean_val)
            cell.font = Font(name="Calibri", size=10, color="0F172A")
            cell.alignment = Alignment(vertical="center", wrap_text=True)
            cell.border = border
        current_row += 1

    if footer_row:
        for col_idx, val in enumerate(footer_row, start=1):
            clean_val = val if isinstance(val, (int, float)) else sanitize_csv_cell(val)
            cell = ws.cell(row=current_row, column=col_idx, value=clean_val)
            cell.font = Font(name="Calibri", size=10, bold=True, color="004B87")
            cell.fill = sub_fill
            cell.border = border

    ws.freeze_panes = f"A{header_row_idx + 1}"

    # Auto-fit column widths sensibly
    for col_idx in range(1, col_count + 1):
        max_len = len(str(headers[col_idx - 1])) if col_idx <= len(headers) else 10
        for row_vals in rows[:200]:
            if col_idx <= len(row_vals):
                max_len = max(max_len, len(str(row_vals[col_idx - 1] or "")))
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max(max_len + 4, 12), 42)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# ==============================================================================
# FEATURE 1 EXPORTS: STUDENT ACADEMIC RECORD (SLIP + MULTI-YEAR HISTORY + BULK)
# ==============================================================================


def build_student_academic_record_pdf(payload: dict[str, Any], section_mode: str = "full") -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=0.45 * inch,
        rightMargin=0.45 * inch,
        topMargin=0.45 * inch,
        bottomMargin=0.45 * inch,
    )
    content_width = A4[0] - (0.9 * inch)
    styles = _make_pdf_styles()
    story: list[Any] = []

    school = payload.get("school", {})
    stu = payload.get("student", {})
    curr = payload.get("current_enrollment")
    sy_label = (curr.get("school_year_label") if curr else "") or school.get("school_year", "")

    doc_title = (
        "STUDENT MULTI-YEAR ACADEMIC HISTORY (SF10-ALIGNED)"
        if section_mode == "history"
        else "STUDENT ENROLLMENT & CLASS LOAD RECORD"
    )
    _append_deped_header(story, styles, school, doc_title, sy_label, content_width)

    # Student General Information Grid
    info_rows: list[list[Any]] = [
        [
            _p("LRN (12 Digits):", styles["cell_bold"]),
            _p(stu.get("lrn", "—"), styles["cell"]),
            _p("Student Full Name:", styles["cell_bold"]),
            _p(stu.get("full_name", "—"), styles["cell_bold"]),
        ],
        [
            _p("Sex / Age:", styles["cell_bold"]),
            _p(f"{stu.get('sex', '—')} / {stu.get('age', '—')} yrs", styles["cell"]),
            _p("Date of Birth:", styles["cell_bold"]),
            _p(stu.get("birth_date_display", "—"), styles["cell"]),
        ],
        [
            _p("Home Address:", styles["cell_bold"]),
            _p(stu.get("home_address", "—"), styles["cell"]),
            _p("Contact Number:", styles["cell_bold"]),
            _p(stu.get("contact_number", "—"), styles["cell"]),
        ],
    ]
    if curr:
        info_rows.extend(
            [
                [
                    _p("Education Level:", styles["cell_bold"]),
                    _p(curr.get("education_level", "—"), styles["cell"]),
                    _p("Grade & Section:", styles["cell_bold"]),
                    _p(curr.get("section_label", "—"), styles["cell_bold"]),
                ],
                [
                    _p("Homeroom Adviser:", styles["cell_bold"]),
                    _p(curr.get("adviser_name", "—"), styles["cell"]),
                    _p("Enrollment Status:", styles["cell_bold"]),
                    _p(curr.get("enrollment_status_label", "—"), styles["cell_bold"]),
                ],
            ]
        )
        if curr.get("is_shs"):
            info_rows.append(
                [
                    _p("SHS Curriculum / Track:", styles["cell_bold"]),
                    _p(f"{curr.get('curriculum_label', '')} — {curr.get('shs_track', '')}", styles["cell"]),
                    _p(f"{curr.get('shs_strand_or_cluster_label', 'Strand')} / Semester:", styles["cell_bold"]),
                    _p(f"{curr.get('shs_strand_or_cluster', '—')} ({curr.get('semester_label', '')})", styles["cell"]),
                ]
            )

    info_tbl = Table(
        info_rows,
        colWidths=[content_width * 0.19, content_width * 0.31, content_width * 0.19, content_width * 0.31],
    )
    info_tbl.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor(BORDER_HEX)),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor(SLATE_BG_HEX)),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor(SLATE_BG_HEX)),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
            ]
        )
    )
    story.append(info_tbl)
    story.append(Spacer(1, 10))

    # Section A: Current Class Load Slip
    if section_mode in ("full", "slip") and curr:
        story.append(
            _p(
                f"Enrolled Subjects & Class Schedule — {curr.get('school_year_label', '')} ({curr.get('semester_label', '')})",
                styles["section_heading"],
            )
        )
        story.append(Spacer(1, 4))

        subj_rows: list[list[Any]] = [
            [
                _p("#", styles["th_center"]),
                _p("Subject Code", styles["th"]),
                _p("Learning Area / Subject Title", styles["th"]),
                _p("Type", styles["th"]),
                _p("Section", styles["th"]),
                _p("Days & Time / Room", styles["th"]),
                _p("Subject Teacher", styles["th"]),
            ]
        ]
        subjects = curr.get("subjects") or []
        if subjects:
            for s in subjects:
                subj_rows.append(
                    [
                        _p(s.get("row_number", ""), styles["cell_center"]),
                        _p(s.get("subject_code", ""), styles["cell_bold"]),
                        _p(s.get("subject_title", ""), styles["cell"]),
                        _p(s.get("subject_type", "Core"), styles["cell"]),
                        _p(s.get("section_name", ""), styles["cell"]),
                        _p(s.get("days_time_room", "—"), styles["cell"]),
                        _p(s.get("teacher_name", "Unassigned"), styles["cell"]),
                    ]
                )
        else:
            subj_rows.append(
                [
                    _p("—", styles["cell_center"]),
                    _p("No scheduled subjects found for this enrollment.", styles["cell"]),
                    "",
                    "",
                    "",
                    "",
                    "",
                ]
            )
        subj_rows.append(
            [
                "",
                _p("TOTAL ENROLLED SUBJECTS", styles["cell_bold"]),
                _p(str(curr.get("total_subjects", 0)), styles["cell_bold"]),
                "",
                "",
                "",
                "",
            ]
        )

        load_tbl = Table(
            subj_rows,
            colWidths=[
                content_width * 0.05,
                content_width * 0.12,
                content_width * 0.25,
                content_width * 0.10,
                content_width * 0.11,
                content_width * 0.21,
                content_width * 0.16,
            ],
            repeatRows=1,
        )
        load_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(NAVY_HEX)),
                    ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor(SLATE_BG_HEX)),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor(BORDER_HEX)),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
                ]
            )
        )
        story.append(load_tbl)
        story.append(Spacer(1, 10))

    # Section B: Multi-Year Academic History (SF10-Aligned)
    if section_mode in ("full", "history"):
        story.append(_p("Multi-Year Academic Record / History (SF10-Aligned)", styles["section_heading"]))
        story.append(Spacer(1, 4))
        groups = payload.get("academic_history") or []
        if not groups:
            story.append(_p("No historical school year enrollment records found.", styles["cell"]))
        for grp in groups:
            story.append(_p(grp.get("group_header", ""), styles["cell_bold"]))
            story.append(Spacer(1, 2))
            h_rows: list[list[Any]] = [
                [
                    _p("#", styles["th_center"]),
                    _p("School Year & Term", styles["th"]),
                    _p("Subject Code", styles["th"]),
                    _p("Learning Area / Subject Title", styles["th"]),
                    _p("Section", styles["th"]),
                    _p("Subject Teacher", styles["th"]),
                    _p("Final Remark / Status", styles["th"]),
                ]
            ]
            for s in grp.get("subjects") or []:
                h_rows.append(
                    [
                        _p(s.get("row_number", ""), styles["cell_center"]),
                        _p(s.get("school_year_term", ""), styles["cell"]),
                        _p(s.get("subject_code", ""), styles["cell_bold"]),
                        _p(s.get("subject_title", ""), styles["cell"]),
                        _p(s.get("section_name", ""), styles["cell"]),
                        _p(s.get("teacher_name", "Unassigned"), styles["cell"]),
                        _p(s.get("final_remark", "Enrolled"), styles["cell_bold"]),
                    ]
                )
            h_rows.append(
                [
                    "",
                    _p(f"Total Subjects: {grp.get('total_subjects', 0)}", styles["cell_bold"]),
                    "",
                    _p(f"Adviser: {grp.get('adviser_name', 'Unassigned')}", styles["cell"]),
                    "",
                    _p("Overall Remark:", styles["cell_bold"]),
                    _p(grp.get("overall_remark", "Enrolled"), styles["cell_bold"]),
                ]
            )
            h_tbl = Table(
                h_rows,
                colWidths=[
                    content_width * 0.05,
                    content_width * 0.18,
                    content_width * 0.11,
                    content_width * 0.25,
                    content_width * 0.11,
                    content_width * 0.16,
                    content_width * 0.14,
                ],
                repeatRows=1,
            )
            h_tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
                        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor(SLATE_BG_HEX)),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor(BORDER_HEX)),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 4),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                        ("TOPPADDING", (0, 0), (-1, -1), 3),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                    ]
                )
            )
            story.append(h_tbl)
            story.append(Spacer(1, 8))

    _append_signatory_block(
        story,
        styles,
        payload.get("signatories", {}),
        payload.get("generated_at", ""),
        payload.get("lrn_reference_code", ""),
        content_width,
    )
    doc.build(story)
    return buf.getvalue()


def build_bulk_academic_directory_pdf(payload: dict[str, Any], filter_summary: str) -> bytes:
    buf = io.BytesIO()
    page_size = landscape(A4)
    doc = SimpleDocTemplate(
        buf,
        pagesize=page_size,
        leftMargin=0.4 * inch,
        rightMargin=0.4 * inch,
        topMargin=0.4 * inch,
        bottomMargin=0.4 * inch,
    )
    content_width = page_size[0] - (0.8 * inch)
    styles = _make_pdf_styles()
    story: list[Any] = []

    school = payload.get("school", {})
    _append_deped_header(
        story,
        styles,
        school,
        "STUDENT ACADEMIC RECORDS & ENROLLMENT DIRECTORY",
        filter_summary,
        content_width,
    )

    rows: list[list[Any]] = [
        [
            _p("#", styles["th_center"]),
            _p("LRN", styles["th"]),
            _p("Student Full Name", styles["th"]),
            _p("Sex", styles["th_center"]),
            _p("Level / Grade & Section", styles["th"]),
            _p("School Year", styles["th"]),
            _p("Adviser", styles["th"]),
            _p("Subjects", styles["th_center"]),
            _p("Status", styles["th"]),
        ]
    ]
    students = payload.get("students") or []
    for idx, s in enumerate(students, start=1):
        rows.append(
            [
                _p(idx, styles["cell_center"]),
                _p(s.get("lrn", ""), styles["cell"]),
                _p(s.get("full_name", ""), styles["cell_bold"]),
                _p(s.get("sex", ""), styles["cell_center"]),
                _p(f"{s.get('section_label', '')} ({s.get('education_level', '')})", styles["cell"]),
                _p(s.get("school_year_label", ""), styles["cell"]),
                _p(s.get("adviser_name", "Unassigned"), styles["cell"]),
                _p(s.get("enrolled_subjects_count", 0), styles["cell_center"]),
                _p(s.get("enrollment_status_label", ""), styles["cell"]),
            ]
        )

    tbl = Table(
        rows,
        colWidths=[
            content_width * 0.04,
            content_width * 0.12,
            content_width * 0.21,
            content_width * 0.06,
            content_width * 0.18,
            content_width * 0.10,
            content_width * 0.14,
            content_width * 0.06,
            content_width * 0.09,
        ],
        repeatRows=1,
    )
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(NAVY_HEX)),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor(BORDER_HEX)),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    story.append(tbl)
    _append_signatory_block(
        story,
        styles,
        {
            "prepared_by_name": "",
            "prepared_by_title": "Homeroom Adviser / School Registrar",
            "approved_by_name": school.get("principal_name", ""),
            "approved_by_title": school.get("principal_title", "School Principal"),
        },
        payload.get("generated_at") or format_datetime_12h(timezone.localtime()),
        f"TOTAL-{len(students)}",
        content_width,
    )
    doc.build(story)
    return buf.getvalue()


# ==============================================================================
# FEATURE 2 EXPORT: PERSONAL ATTENDANCE HISTORY (START OF SYSTEM USE -> TODAY)
# ==============================================================================


def build_personal_attendance_pdf(payload: dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=0.45 * inch,
        rightMargin=0.45 * inch,
        topMargin=0.45 * inch,
        bottomMargin=0.45 * inch,
    )
    content_width = A4[0] - (0.9 * inch)
    styles = _make_pdf_styles()
    story: list[Any] = []

    school = payload.get("school", {})
    u = payload.get("user_info", {})
    f = payload.get("filters", {})
    s = payload.get("summary", {})

    _append_deped_header(
        story,
        styles,
        school,
        "PERSONAL ATTENDANCE HISTORY REPORT",
        f"Range: {f.get('date_range_label', 'All Time')} | Status Filter: {f.get('status', 'ALL')}",
        content_width,
    )

    meta_tbl = Table(
        [
            [
                _p("Name:", styles["cell_bold"]),
                _p(u.get("full_name", "—"), styles["cell_bold"]),
                _p("Employee ID:", styles["cell_bold"]),
                _p(u.get("employee_id", "—"), styles["cell"]),
            ],
            [
                _p("Position / Role:", styles["cell_bold"]),
                _p(f"{u.get('position', '')} ({u.get('role', '')})", styles["cell"]),
                _p("Department:", styles["cell_bold"]),
                _p(u.get("department", "—"), styles["cell"]),
            ],
            [
                _p("First Recorded Date:", styles["cell_bold"]),
                _p(s.get("first_recorded_display", "—"), styles["cell"]),
                _p("Attendance Rate:", styles["cell_bold"]),
                _p(
                    f"{s.get('attendance_rate', 0)}% ({s.get('total_days_logged', 0)} days logged | "
                    f"Present: {s.get('present_count', 0)}, Late: {s.get('late_count', 0)}, Absent: {s.get('absent_count', 0)})",
                    styles["cell_bold"],
                ),
            ],
        ],
        colWidths=[content_width * 0.18, content_width * 0.32, content_width * 0.18, content_width * 0.32],
    )
    meta_tbl.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor(BORDER_HEX)),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor(SLATE_BG_HEX)),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor(SLATE_BG_HEX)),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
            ]
        )
    )
    story.append(meta_tbl)
    story.append(Spacer(1, 8))

    rows: list[list[Any]] = [
        [
            _p("Date", styles["th"]),
            _p("Day", styles["th"]),
            _p("School Year", styles["th"]),
            _p("Time In", styles["th_center"]),
            _p("Time Out", styles["th_center"]),
            _p("Verification Method", styles["th"]),
            _p("Status", styles["th_center"]),
            _p("Remarks", styles["th"]),
        ]
    ]
    records = payload.get("records") or []
    for r in records:
        rows.append(
            [
                _p(r.get("date_display", ""), styles["cell"]),
                _p(r.get("day_short", ""), styles["cell"]),
                _p(r.get("school_year", ""), styles["cell"]),
                _p(r.get("time_in", "—"), styles["cell_center"]),
                _p(r.get("time_out", "—"), styles["cell_center"]),
                _p(r.get("verification_method", ""), styles["cell"]),
                _p(r.get("status_label", ""), styles["cell_center"]),
                _p(r.get("remarks", "—"), styles["cell"]),
            ]
        )
    if not records:
        rows.append([_p("No attendance records matched the selected filter.", styles["cell"]), "", "", "", "", "", "", ""])

    tbl = Table(
        rows,
        colWidths=[
            content_width * 0.12,
            content_width * 0.07,
            content_width * 0.12,
            content_width * 0.10,
            content_width * 0.10,
            content_width * 0.18,
            content_width * 0.10,
            content_width * 0.21,
        ],
        repeatRows=1,
    )
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(NAVY_HEX)),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor(BORDER_HEX)),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    story.append(tbl)
    _append_signatory_block(
        story,
        styles,
        {
            "prepared_by_name": u.get("full_name", ""),
            "prepared_by_title": "Employee / Teacher Signature",
            "approved_by_name": school.get("principal_name", ""),
            "approved_by_title": school.get("principal_title", "School Principal"),
        },
        payload.get("generated_at", ""),
        f"EMP-{u.get('employee_id', 'USER')}",
        content_width,
    )
    doc.build(story)
    return buf.getvalue()


# ==============================================================================
# FEATURE 3 EXPORTS: ALL-STUDENTS & INDIVIDUAL STUDENT ATTENDANCE HISTORY
# ==============================================================================


def build_student_attendance_history_pdf(payload: dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    page_size = landscape(A4)
    doc = SimpleDocTemplate(
        buf,
        pagesize=page_size,
        leftMargin=0.4 * inch,
        rightMargin=0.4 * inch,
        topMargin=0.4 * inch,
        bottomMargin=0.4 * inch,
    )
    content_width = page_size[0] - (0.8 * inch)
    styles = _make_pdf_styles()
    story: list[Any] = []

    school = payload.get("school", {})
    f = payload.get("filters", {})
    s = payload.get("summary", {})
    view_mode = payload.get("view_mode", "summary")

    _append_deped_header(
        story,
        styles,
        school,
        "STUDENT ATTENDANCE HISTORY REPORT (SF2-ALIGNED)",
        f"Section: {f.get('section_label', 'All')} | Period: {f.get('date_range_label', 'All Time')} | Status: {f.get('status', 'ALL')}",
        content_width,
    )

    sum_tbl = Table(
        [
            [
                _p(f"Students: {s.get('total_students', 0)}", styles["cell_bold"]),
                _p(f"Total Logs: {s.get('total_logs', 0)}", styles["cell_bold"]),
                _p(f"Present: {s.get('present_count', 0)}", styles["cell_bold"]),
                _p(f"Late: {s.get('late_count', 0)}", styles["cell_bold"]),
                _p(f"Absent: {s.get('absent_count', 0)}", styles["cell_bold"]),
                _p(f"Excused: {s.get('excused_count', 0)}", styles["cell_bold"]),
                _p(f"Attendance Rate: {s.get('attendance_rate', 0)}%", styles["cell_bold"]),
            ]
        ],
        colWidths=[content_width / 7.0] * 7,
    )
    sum_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(SLATE_BG_HEX)),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor(BORDER_HEX)),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(sum_tbl)
    story.append(Spacer(1, 8))

    if view_mode == "daily":
        rows: list[list[Any]] = [
            [
                _p("Date", styles["th"]),
                _p("LRN", styles["th"]),
                _p("Student Name", styles["th"]),
                _p("Sex", styles["th_center"]),
                _p("Grade & Section", styles["th"]),
                _p("Time In", styles["th_center"]),
                _p("Status", styles["th_center"]),
                _p("Recorded By", styles["th"]),
                _p("Remarks", styles["th"]),
            ]
        ]
        for r in payload.get("daily_logs") or []:
            rows.append(
                [
                    _p(f"{r.get('date_display', '')} ({r.get('day_of_week', '')})", styles["cell"]),
                    _p(r.get("lrn", ""), styles["cell"]),
                    _p(r.get("full_name", ""), styles["cell_bold"]),
                    _p(r.get("sex", ""), styles["cell_center"]),
                    _p(r.get("section_label", ""), styles["cell"]),
                    _p(r.get("time_in", "—"), styles["cell_center"]),
                    _p(r.get("status_label", ""), styles["cell_center"]),
                    _p(r.get("recorded_by", ""), styles["cell"]),
                    _p(r.get("remarks", "—"), styles["cell"]),
                ]
            )
        col_widths = [
            content_width * 0.12,
            content_width * 0.11,
            content_width * 0.20,
            content_width * 0.06,
            content_width * 0.14,
            content_width * 0.08,
            content_width * 0.08,
            content_width * 0.11,
            content_width * 0.10,
        ]
    else:
        rows = [
            [
                _p("#", styles["th_center"]),
                _p("LRN", styles["th"]),
                _p("Student Name", styles["th"]),
                _p("Sex", styles["th_center"]),
                _p("Grade & Section", styles["th"]),
                _p("Days", styles["th_center"]),
                _p("Present", styles["th_center"]),
                _p("Late", styles["th_center"]),
                _p("Absent", styles["th_center"]),
                _p("Excused", styles["th_center"]),
                _p("Rate (%)", styles["th_center"]),
            ]
        ]
        for idx, r in enumerate(payload.get("student_summaries") or [], start=1):
            rows.append(
                [
                    _p(idx, styles["cell_center"]),
                    _p(r.get("lrn", ""), styles["cell"]),
                    _p(r.get("full_name", ""), styles["cell_bold"]),
                    _p(r.get("sex", ""), styles["cell_center"]),
                    _p(r.get("section_label", ""), styles["cell"]),
                    _p(r.get("total_days", 0), styles["cell_center"]),
                    _p(r.get("present_count", 0), styles["cell_center"]),
                    _p(r.get("late_count", 0), styles["cell_center"]),
                    _p(r.get("absent_count", 0), styles["cell_center"]),
                    _p(r.get("excused_count", 0), styles["cell_center"]),
                    _p(f"{r.get('attendance_rate', 0)}%", styles["cell_center"]),
                ]
            )
        col_widths = [
            content_width * 0.04,
            content_width * 0.12,
            content_width * 0.24,
            content_width * 0.06,
            content_width * 0.18,
            content_width * 0.06,
            content_width * 0.06,
            content_width * 0.06,
            content_width * 0.06,
            content_width * 0.06,
            content_width * 0.06,
        ]

    tbl = Table(rows, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(NAVY_HEX)),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor(BORDER_HEX)),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    story.append(tbl)
    _append_signatory_block(
        story,
        styles,
        payload.get("signatories", {}),
        payload.get("generated_at", ""),
        f"ATT-{view_mode.upper()}",
        content_width,
    )
    doc.build(story)
    return buf.getvalue()


def build_student_timeline_pdf(payload: dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=0.45 * inch,
        rightMargin=0.45 * inch,
        topMargin=0.45 * inch,
        bottomMargin=0.45 * inch,
    )
    content_width = A4[0] - (0.9 * inch)
    styles = _make_pdf_styles()
    story: list[Any] = []

    school = payload.get("school", {})
    stu = payload.get("student", {})
    f = payload.get("filters", {})
    s = payload.get("summary", {})

    _append_deped_header(
        story,
        styles,
        school,
        "INDIVIDUAL STUDENT ATTENDANCE TIMELINE",
        f"Period: {f.get('date_range_label', 'All Time')} | Status: {f.get('status', 'ALL')}",
        content_width,
    )

    info_tbl = Table(
        [
            [
                _p("Student Name:", styles["cell_bold"]),
                _p(stu.get("full_name", "—"), styles["cell_bold"]),
                _p("LRN:", styles["cell_bold"]),
                _p(stu.get("lrn", "—"), styles["cell"]),
            ],
            [
                _p("Grade & Section:", styles["cell_bold"]),
                _p(stu.get("section_label", "—"), styles["cell"]),
                _p("Homeroom Adviser:", styles["cell_bold"]),
                _p(stu.get("adviser_name", "—"), styles["cell"]),
            ],
            [
                _p("First Recorded Date:", styles["cell_bold"]),
                _p(s.get("first_recorded_display", "—"), styles["cell"]),
                _p("Summary Totals:", styles["cell_bold"]),
                _p(
                    f"Present: {s.get('present_count', 0)} | Late: {s.get('late_count', 0)} | "
                    f"Absent: {s.get('absent_count', 0)} | Excused: {s.get('excused_count', 0)} "
                    f"({s.get('attendance_rate', 0)}%)",
                    styles["cell_bold"],
                ),
            ],
        ],
        colWidths=[content_width * 0.19, content_width * 0.31, content_width * 0.19, content_width * 0.31],
    )
    info_tbl.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor(BORDER_HEX)),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor(SLATE_BG_HEX)),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor(SLATE_BG_HEX)),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
            ]
        )
    )
    story.append(info_tbl)
    story.append(Spacer(1, 8))

    groups = payload.get("grouped_timeline") or []
    if not groups:
        story.append(_p("No attendance logs found for this student in the selected range.", styles["cell"]))

    for grp in groups:
        story.append(
            _p(
                f"{grp.get('group_header', '')}  —  Present: {grp.get('present_count', 0)}, "
                f"Late: {grp.get('late_count', 0)}, Absent: {grp.get('absent_count', 0)}, "
                f"Excused: {grp.get('excused_count', 0)}",
                styles["section_heading"],
            )
        )
        story.append(Spacer(1, 3))
        rows: list[list[Any]] = [
            [
                _p("Date", styles["th"]),
                _p("Day", styles["th"]),
                _p("Section", styles["th"]),
                _p("Time In", styles["th_center"]),
                _p("Status", styles["th_center"]),
                _p("Recorded By", styles["th"]),
                _p("Remarks", styles["th"]),
            ]
        ]
        for r in grp.get("records") or []:
            rows.append(
                [
                    _p(r.get("date_display", ""), styles["cell"]),
                    _p(r.get("day_short", ""), styles["cell"]),
                    _p(r.get("section_label", ""), styles["cell"]),
                    _p(r.get("time_in", "—"), styles["cell_center"]),
                    _p(r.get("status_label", ""), styles["cell_center"]),
                    _p(r.get("recorded_by", ""), styles["cell"]),
                    _p(r.get("remarks", "—"), styles["cell"]),
                ]
            )
        tbl = Table(
            rows,
            colWidths=[
                content_width * 0.14,
                content_width * 0.08,
                content_width * 0.18,
                content_width * 0.11,
                content_width * 0.11,
                content_width * 0.18,
                content_width * 0.20,
            ],
            repeatRows=1,
        )
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor(BORDER_HEX)),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]
            )
        )
        story.append(tbl)
        story.append(Spacer(1, 8))

    _append_signatory_block(
        story,
        styles,
        payload.get("signatories", {}),
        payload.get("generated_at", ""),
        f"LRN-{stu.get('lrn', '')}",
        content_width,
    )
    doc.build(story)
    return buf.getvalue()


# ==============================================================================
# 30-DAY SARDO RISK LIST & LOAFING INCIDENT REPORT PDF EXPORTS
# ==============================================================================

_XML_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_STRIPE_BG_HEX = "#F8FAFC"
_DANGER_HEX = "#B91C1C"
_DANGER_BG_HEX = "#FEF2F2"
_WARNING_HEX = "#B45309"
_WARNING_BG_HEX = "#FFFBEB"
_SUCCESS_HEX = "#047857"
_SUCCESS_BG_HEX = "#ECFDF5"
_INFO_HEX = "#0369A1"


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


def build_sardo_risk_list_pdf(payload: dict[str, Any]) -> bytes:
    """Build official A4 Landscape PDF for the 30-Day SARDO Risk List."""
    buf = io.BytesIO()
    page_size = landscape(A4)
    doc = SimpleDocTemplate(
        buf,
        pagesize=page_size,
        leftMargin=0.4 * inch,
        rightMargin=0.4 * inch,
        topMargin=0.4 * inch,
        bottomMargin=0.6 * inch,
        title="30-Day SARDO Risk List",
        author="AttendSure",
    )
    content_width = page_size[0] - (0.8 * inch)
    styles = _make_pdf_styles()
    empty_style = ParagraphStyle(
        "SardoEmpty",
        parent=styles["cell_center"],
        fontName="Helvetica-Oblique",
        fontSize=8.5,
        textColor=colors.HexColor("#475569"),
    )
    story: list[Any] = []

    school = payload.get("school", {})
    filters = payload.get("filters", {})
    summary = payload.get("summary", {})
    students = payload.get("students") or []
    generated_at = str(payload.get("generated_at") or "")

    _append_deped_header(
        story,
        styles,
        school,
        "30-Day SARDO Risk List",
        _school_header_subtitle(school),
        content_width,
    )

    meta_tbl = Table(
        [
            [
                _p_safe("Active School Year:", styles["cell_bold"]),
                _p_safe(payload.get("school_year") or "—", styles["cell"]),
                _p_safe("30-Day Coverage Range:", styles["cell_bold"]),
                _p_safe(payload.get("coverage_range") or "Last 30 Days", styles["cell"]),
            ],
            [
                _p_safe("Applied Filters:", styles["cell_bold"]),
                _p_safe(filters.get("summary_text") or "All Students", styles["cell"]),
                _p_safe("Generated Date & Time:", styles["cell_bold"]),
                _p_safe(generated_at or "—", styles["cell"]),
            ],
        ],
        colWidths=[
            content_width * 0.14,
            content_width * 0.42,
            content_width * 0.17,
            content_width * 0.27,
        ],
    )
    meta_tbl.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor(BORDER_HEX)),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor(SLATE_BG_HEX)),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor(SLATE_BG_HEX)),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
            ]
        )
    )
    story.append(meta_tbl)
    story.append(Spacer(1, 7))

    total_flagged = int(summary.get("total_flagged", len(students)))
    total_eval = int(summary.get("total_evaluated", 0))
    crit_count = int(summary.get("critical_sardo_count", 0))
    warn_count = int(summary.get("early_warning_count", 0))

    summary_tbl = Table(
        [
            [
                _p_safe_two_lines(
                    f"Total Flagged Students: {total_flagged}",
                    f"Evaluated {total_eval} active enrolled student(s)",
                    styles["cell_center"],
                ),
                Paragraph(
                    f'<font color="{_DANGER_HEX}"><b>Critical SARDO: {crit_count}</b></font>'
                    '<br/><font size="6.7" color="#475569">High dropout risk — immediate action</font>',
                    styles["cell_center"],
                ),
                Paragraph(
                    f'<font color="{_WARNING_HEX}"><b>Early Warning: {warn_count}</b></font>'
                    '<br/><font size="6.7" color="#475569">Adviser counseling &amp; follow-up</font>',
                    styles["cell_center"],
                ),
            ]
        ],
        colWidths=[content_width / 3.0] * 3,
    )
    summary_tbl.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor(BORDER_HEX)),
                ("BACKGROUND", (0, 0), (0, 0), colors.HexColor(SLATE_BG_HEX)),
                ("BACKGROUND", (1, 0), (1, 0), colors.HexColor(_DANGER_BG_HEX)),
                ("BACKGROUND", (2, 0), (2, 0), colors.HexColor(_WARNING_BG_HEX)),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(summary_tbl)
    story.append(Spacer(1, 8))

    rows: list[list[Any]] = [
        [
            _p_safe("#", styles["th_center"]),
            _p_safe("LRN", styles["th"]),
            _p_safe("Student Name", styles["th"]),
            _p_safe("Grade & Section", styles["th"]),
            _p_safe("Adviser", styles["th"]),
            _p_safe("Absences (30d)", styles["th_center"]),
            _p_safe("Cutting (30d)", styles["th_center"]),
            _p_safe("Late (30d)", styles["th_center"]),
            _p_safe("Risk Score", styles["th_center"]),
            _p_safe("Risk Level", styles["th_center"]),
        ]
    ]

    table_styles: list[Any] = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(NAVY_HEX)),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor(BORDER_HEX)),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
    ]

    if students:
        for idx, st in enumerate(students, start=1):
            is_crit = str(st.get("risk_level") or "").upper() == "CRITICAL_SARDO"
            late_days = int(st.get("late_days_30d", 0))
            m_lates = int(st.get("morning_late_scans_30d", 0))
            late_display = f"{late_days} ({m_lates} AM)" if m_lates > 0 else str(late_days)
            risk_label = st.get("risk_level_label") or ("Critical SARDO" if is_crit else "Early Warning")
            risk_color = _DANGER_HEX if is_crit else _WARNING_HEX

            rows.append(
                [
                    _p_safe(idx, styles["cell_center"]),
                    _p_safe(st.get("lrn") or "—", styles["cell"]),
                    _p_safe(st.get("full_name") or "—", styles["cell_bold"]),
                    _p_safe(st.get("section") or "—", styles["cell"]),
                    _p_safe(st.get("adviser_name") or "Unassigned", styles["cell"]),
                    _p_safe(st.get("absent_days_30d", 0), styles["cell_center"]),
                    _p_safe(st.get("cutting_days_30d", 0), styles["cell_center"]),
                    _p_safe(late_display, styles["cell_center"]),
                    _p_safe_colored_bold(f"{st.get('risk_score', 0)}%", styles["cell_center"], risk_color),
                    _p_safe_colored_bold(risk_label, styles["cell_center"], risk_color),
                ]
            )
            if idx % 2 == 0:
                table_styles.append(("BACKGROUND", (0, idx), (-1, idx), colors.HexColor(_STRIPE_BG_HEX)))
    else:
        rows.append(
            [
                _p_safe("No students flagged under the selected filters.", empty_style),
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
            ]
        )
        table_styles.extend(
            [
                ("SPAN", (0, 1), (-1, 1)),
                ("TOPPADDING", (0, 1), (-1, 1), 16),
                ("BOTTOMPADDING", (0, 1), (-1, 1), 16),
                ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor(_STRIPE_BG_HEX)),
            ]
        )

    tbl = Table(
        rows,
        colWidths=[
            content_width * 0.04,
            content_width * 0.11,
            content_width * 0.19,
            content_width * 0.14,
            content_width * 0.14,
            content_width * 0.07,
            content_width * 0.07,
            content_width * 0.07,
            content_width * 0.07,
            content_width * 0.10,
        ],
        repeatRows=1,
    )
    tbl.setStyle(TableStyle(table_styles))
    story.append(tbl)

    _append_report_signatory_block(story, styles, payload.get("signatories", {}), content_width)

    footer_left = f"AttendSure  |  30-Day SARDO Risk List  |  Generated: {generated_at}"
    doc.build(
        story,
        canvasmaker=lambda *a, **kw: _NumberedCanvas(*a, footer_left=footer_left, **kw),
    )
    return buf.getvalue()


def build_loafing_incident_report_pdf(payload: dict[str, Any]) -> bytes:
    """Build official A4 Landscape PDF for the Loafing and Campus Monitoring Incident Report."""
    buf = io.BytesIO()
    page_size = landscape(A4)
    doc = SimpleDocTemplate(
        buf,
        pagesize=page_size,
        leftMargin=0.4 * inch,
        rightMargin=0.4 * inch,
        topMargin=0.4 * inch,
        bottomMargin=0.6 * inch,
        title="Loafing and Campus Monitoring Incident Report",
        author="AttendSure",
    )
    content_width = page_size[0] - (0.8 * inch)
    styles = _make_pdf_styles()
    empty_style = ParagraphStyle(
        "LoafingEmpty",
        parent=styles["cell_center"],
        fontName="Helvetica-Oblique",
        fontSize=8.5,
        textColor=colors.HexColor("#475569"),
    )
    story: list[Any] = []

    school = payload.get("school", {})
    filters = payload.get("filters", {})
    summary = payload.get("summary", {})
    by_type = summary.get("by_type") or {}
    incidents = payload.get("incidents") or []
    generated_at = str(payload.get("generated_at") or "")

    _append_deped_header(
        story,
        styles,
        school,
        "Loafing and Campus Monitoring Incident Report",
        _school_header_subtitle(school),
        content_width,
    )

    meta_tbl = Table(
        [
            [
                _p_safe("Date Range:", styles["cell_bold"]),
                _p_safe(payload.get("date_range_display") or "All Recorded Dates", styles["cell"]),
                _p_safe("Generated Date & Time:", styles["cell_bold"]),
                _p_safe(generated_at or "—", styles["cell"]),
            ],
            [
                _p_safe("Applied Filters:", styles["cell_bold"]),
                _p_safe(filters.get("summary_text") or "All Incidents", styles["cell"]),
                "",
                "",
            ],
        ],
        colWidths=[
            content_width * 0.13,
            content_width * 0.43,
            content_width * 0.17,
            content_width * 0.27,
        ],
    )
    meta_tbl.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor(BORDER_HEX)),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor(SLATE_BG_HEX)),
                ("BACKGROUND", (2, 0), (2, 0), colors.HexColor(SLATE_BG_HEX)),
                ("SPAN", (1, 1), (3, 1)),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
            ]
        )
    )
    story.append(meta_tbl)
    story.append(Spacer(1, 7))

    total_inc = int(summary.get("total_incidents", len(incidents)))
    open_inc = int(summary.get("open_count", 0))
    resolved_inc = int(summary.get("resolved_count", 0))

    top_summary_tbl = Table(
        [
            [
                _p_safe_colored_bold(f"Total Incidents: {total_inc}", styles["cell_center"], NAVY_HEX),
                _p_safe_colored_bold(f"Open Alerts: {open_inc}", styles["cell_center"], _DANGER_HEX),
                _p_safe_colored_bold(f"Resolved Incidents: {resolved_inc}", styles["cell_center"], _SUCCESS_HEX),
            ]
        ],
        colWidths=[content_width / 3.0] * 3,
    )
    top_summary_tbl.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor(BORDER_HEX)),
                ("BACKGROUND", (0, 0), (0, 0), colors.HexColor(SLATE_BG_HEX)),
                ("BACKGROUND", (1, 0), (1, 0), colors.HexColor(_DANGER_BG_HEX)),
                ("BACKGROUND", (2, 0), (2, 0), colors.HexColor(_SUCCESS_BG_HEX)),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 4.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
            ]
        )
    )
    story.append(top_summary_tbl)

    type_summary_tbl = Table(
        [
            [
                _p_safe(
                    f"Teacher Outside School Boundary: {int(by_type.get('TEACHER_OUTSIDE_GEOFENCE', 0))}",
                    styles["cell_center"],
                ),
                _p_safe(
                    f"Teacher Phone Signal Lost: {int(by_type.get('TEACHER_SIGNAL_LOST', 0))}",
                    styles["cell_center"],
                ),
                _p_safe(
                    f"Student Class Cutting: {int(by_type.get('STUDENT_CUTTING_CLASS', 0))}",
                    styles["cell_center"],
                ),
                _p_safe(
                    f"Expired Pass: {int(by_type.get('EXPIRED_EXIT_PASS', 0))}",
                    styles["cell_center"],
                ),
            ]
        ],
        colWidths=[content_width / 4.0] * 4,
    )
    type_summary_tbl.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor(BORDER_HEX)),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(_STRIPE_BG_HEX)),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(type_summary_tbl)
    story.append(Spacer(1, 8))

    rows: list[list[Any]] = [
        [
            _p_safe("#", styles["th_center"]),
            _p_safe("Detected Date & Time", styles["th"]),
            _p_safe("Incident Type", styles["th"]),
            _p_safe("Person Involved", styles["th"]),
            _p_safe("Details / Remarks", styles["th"]),
            _p_safe("Status", styles["th_center"]),
            _p_safe("Reviewed By", styles["th"]),
            _p_safe("Resolved Date & Time", styles["th"]),
        ]
    ]

    table_styles: list[Any] = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(NAVY_HEX)),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor(BORDER_HEX)),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
    ]

    if incidents:
        for idx, inc in enumerate(incidents, start=1):
            st_code = str(inc.get("status") or "").upper()
            if st_code in ("OPEN", "CONFIRMED_LOAFING"):
                st_color = _DANGER_HEX
            elif st_code == "RETURNED":
                st_color = _SUCCESS_HEX
            elif st_code == "EXCUSED":
                st_color = _INFO_HEX
            else:
                st_color = "#0F172A"

            rows.append(
                [
                    _p_safe(idx, styles["cell_center"]),
                    _p_safe(inc.get("detected_at_display") or "—", styles["cell"]),
                    _p_safe(inc.get("incident_type_label") or "—", styles["cell_bold"]),
                    _p_safe_two_lines(
                        inc.get("person_name") or "Unknown",
                        inc.get("person_context") or "",
                        styles["cell"],
                    ),
                    _p_safe(inc.get("details_text") or "—", styles["cell"]),
                    _p_safe_colored_bold(
                        inc.get("status_label") or st_code or "—",
                        styles["cell_center"],
                        st_color,
                    ),
                    _p_safe(inc.get("reviewed_by_name") or "—", styles["cell"]),
                    _p_safe(inc.get("resolved_at_display") or "—", styles["cell"]),
                ]
            )
            if idx % 2 == 0:
                table_styles.append(("BACKGROUND", (0, idx), (-1, idx), colors.HexColor(_STRIPE_BG_HEX)))
    else:
        rows.append(
            [
                _p_safe("No loafing incidents recorded for the selected filters.", empty_style),
                "",
                "",
                "",
                "",
                "",
                "",
                "",
            ]
        )
        table_styles.extend(
            [
                ("SPAN", (0, 1), (-1, 1)),
                ("TOPPADDING", (0, 1), (-1, 1), 16),
                ("BOTTOMPADDING", (0, 1), (-1, 1), 16),
                ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor(_STRIPE_BG_HEX)),
            ]
        )

    tbl = Table(
        rows,
        colWidths=[
            content_width * 0.04,
            content_width * 0.12,
            content_width * 0.14,
            content_width * 0.18,
            content_width * 0.23,
            content_width * 0.09,
            content_width * 0.10,
            content_width * 0.10,
        ],
        repeatRows=1,
    )
    tbl.setStyle(TableStyle(table_styles))
    story.append(tbl)

    _append_report_signatory_block(story, styles, payload.get("signatories", {}), content_width)

    footer_left = f"AttendSure  |  Loafing Incident Report  |  Generated: {generated_at}"
    doc.build(
        story,
        canvasmaker=lambda *a, **kw: _NumberedCanvas(*a, footer_left=footer_left, **kw),
    )
    return buf.getvalue()
