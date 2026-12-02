# AttendSure Backend - Academic Record & Attendance History PDF Exporters
# File: D:\AttendSure_V3\backend\apps\reports\exports\academic_pdfs.py

from __future__ import annotations

import io
from typing import Any

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Spacer, Table, TableStyle

from common.time_utils import format_datetime_12h
from .pdf_base import (
    BORDER_HEX,
    NAVY_HEX,
    SLATE_BG_HEX,
    _append_deped_header,
    _append_signatory_block,
    _make_pdf_styles,
    _p,
)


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
