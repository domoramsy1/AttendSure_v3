# AttendSure Backend - Academic Records & Attendance History API Views
# File: D:\AttendSure_V3\backend\apps\reports\history_views.py

"""
Canonical /api/v1/reports/ endpoints for:
- Sorted & grouped Filter Metadata (Feature 4)
- Student Academic Profile, Class Load Slip & Multi-Year SF10 History (Feature 1)
- Full Personal Attendance History (Start of System Use -> Present) (Feature 2)
- All-Students Attendance History & Individual Student Timeline (Feature 3)
"""

from __future__ import annotations

import math
from typing import Any

from django.utils import timezone
from rest_framework import renderers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from common.audit import record_audit_log
from common.exceptions import AppError
from common.permissions import IsTeacherOrLeader
from .academic_records import (
    get_filter_metadata,
    get_student_academic_record,
    list_student_academic_directory,
)
from .attendance_history import (
    get_personal_attendance_history,
    get_student_attendance_history,
    get_student_individual_attendance_timeline,
)
from .document_exports import (
    build_bulk_academic_directory_pdf,
    build_file_response,
    build_personal_attendance_pdf,
    build_student_academic_record_pdf,
    build_student_attendance_history_pdf,
    build_student_timeline_pdf,
    render_csv_bytes,
    render_xlsx_bytes,
    safe_download_filename,
)

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class _BinaryPassthroughRenderer(renderers.BaseRenderer):
    media_type = "*/*"
    format = "bin"
    charset = None
    render_style = "binary"

    def render(self, data, accepted_media_type=None, renderer_context=None):
        return data


EXPORT_RENDERERS = [renderers.JSONRenderer, _BinaryPassthroughRenderer]


def _parse_opt_pos_int(raw: Any, name: str) -> int | None:
    if raw is None:
        return None
    s = str(raw).strip()
    if not s or s.upper() == "ALL":
        return None
    if not s.isascii() or not s.isdigit() or int(s) <= 0:
        raise AppError(f"INVALID_{name.upper()}", f"{name} must be a positive whole number.", 400)
    return int(s)


def _parse_pagination(params: Any) -> tuple[int, int | None]:
    raw_page = str(params.get("page") or "1").strip()
    if not raw_page.isascii() or not raw_page.isdigit() or int(raw_page) < 1:
        raise AppError("INVALID_PAGE", "Page must be a positive whole number.", 400)
    page = int(raw_page)

    raw_size = str(params.get("page_size") or "25").strip().upper()
    if raw_size in ("ALL", "MAX"):
        return 1, None
    if not raw_size.isascii() or not raw_size.isdigit() or int(raw_size) < 1:
        raise AppError("INVALID_PAGE_SIZE", "Page size must be a positive whole number or ALL.", 400)
    return page, min(500, int(raw_size))


def _paginate_list(items: list[Any], page: int, page_size: int | None) -> dict[str, Any]:
    total = len(items)
    if page_size is None:
        return {
            "count": total,
            "total_pages": 1,
            "current_page": 1,
            "page_size": total or 25,
            "items": items,
        }
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    safe_page = min(page, total_pages)
    start = (safe_page - 1) * page_size
    return {
        "count": total,
        "total_pages": total_pages,
        "current_page": safe_page,
        "page_size": page_size,
        "items": items[start : start + page_size],
    }


def _parse_export_format(params: Any) -> str:
    fmt = str(params.get("export_format") or "json").strip().lower()
    if fmt in ("excel", "xls"):
        fmt = "xlsx"
    if fmt not in ("json", "pdf", "csv", "xlsx"):
        raise AppError(
            "INVALID_EXPORT_FORMAT",
            "Export format must be json, pdf, csv, or xlsx.",
            400,
        )
    return fmt


def _stamp() -> str:
    return timezone.localtime().strftime("%Y%m%d_%H%M")


class FilterMetadataView(APIView):
    """
    GET /api/v1/reports/filter-metadata/
    Returns role-scoped School Years (newest-first), Grade Levels (numeric 7-12, grouped JHS/SHS),
    and Sections (grouped by Grade Level, sorted A-Z with natural numeric tie-breaking).
    """

    permission_classes = [IsTeacherOrLeader]

    def get(self, request):
        sy_id = _parse_opt_pos_int(request.query_params.get("school_year_id"), "school_year_id")
        gl_id = _parse_opt_pos_int(request.query_params.get("grade_level_id"), "grade_level_id")
        include_hist = str(request.query_params.get("include_historical", "1")).strip().lower() not in (
            "0",
            "false",
            "no",
        )
        return Response(
            get_filter_metadata(
                user=request.user,
                school_year_id=sy_id,
                grade_level_id=gl_id,
                include_historical=include_hist,
            ),
            status=status.HTTP_200_OK,
        )


class StudentAcademicRecordListView(APIView):
    """
    GET /api/v1/reports/student-academic-records/
    Lists accessible students for Student Academic Records & supports bulk full-dataset
    CSV / Excel (.xlsx) / PDF exports.
    """

    permission_classes = [IsTeacherOrLeader]
    renderer_classes = EXPORT_RENDERERS

    def get(self, request):
        sy_id = _parse_opt_pos_int(request.query_params.get("school_year_id"), "school_year_id")
        gl_id = _parse_opt_pos_int(request.query_params.get("grade_level_id"), "grade_level_id")
        sec_id = _parse_opt_pos_int(request.query_params.get("section_id"), "section_id")
        status_filter = str(request.query_params.get("status") or "ALL").strip()
        search = str(request.query_params.get("search") or "").strip()[:80]
        sort_mode = str(request.query_params.get("sort_mode") or "az").strip().lower()
        export_fmt = _parse_export_format(request.query_params)

        payload = list_student_academic_directory(
            user=request.user,
            request=request,
            school_year_id=sy_id,
            grade_level_id=gl_id,
            section_id=sec_id,
            status_filter=status_filter,
            search=search,
            sort_mode=sort_mode,
        )
        students = payload["students"]

        if export_fmt != "json":
            record_audit_log(
                request=request,
                table_name="deped_reports",
                record_id=sec_id or 0,
                action="EXPORT",
                new_data={
                    "report": "student_academic_records_bulk",
                    "format": export_fmt,
                    "count": len(students),
                },
            )
            headers = [
                "LRN",
                "Student Full Name",
                "Sex",
                "Age",
                "Education Level",
                "Grade & Section",
                "School Year",
                "Homeroom Adviser",
                "Curriculum / Track",
                "Strand / Elective Cluster",
                "Enrolled Subjects",
                "School Years Logged",
                "Enrollment Status",
            ]
            rows = [
                [
                    s["lrn"],
                    s["full_name"],
                    s["sex"],
                    s["age"] if s["age"] is not None else "",
                    s["education_level"],
                    s["section_label"],
                    s["school_year_label"],
                    s["adviser_name"],
                    s["shs_track"] or s["education_level"],
                    s["shs_strand_or_cluster"] or "—",
                    s["enrolled_subjects_count"],
                    s["school_years_count"],
                    s["enrollment_status_label"],
                ]
                for s in students
            ]
            if export_fmt == "csv":
                return build_file_response(
                    render_csv_bytes(headers, rows),
                    "text/csv; charset=utf-8",
                    safe_download_filename(f"AttendSure_Academic_Directory_{_stamp()}", "csv"),
                )
            if export_fmt == "xlsx":
                return build_file_response(
                    render_xlsx_bytes(
                        sheet_title="Academic Records",
                        title=f"{payload['school'].get('school_name') or 'AttendSure'} — Student Academic Directory",
                        subtitle_lines=[
                            f"Total Students: {len(students)} | Sort: {payload['sort_mode'].upper()}"
                        ],
                        headers=headers,
                        rows=rows,
                    ),
                    XLSX_MIME,
                    safe_download_filename(f"AttendSure_Academic_Directory_{_stamp()}", "xlsx"),
                )
            filter_summary = f"Total Students: {len(students)}"
            pdf_bytes = build_bulk_academic_directory_pdf(payload, filter_summary)
            return build_file_response(
                pdf_bytes,
                "application/pdf",
                safe_download_filename(f"AttendSure_Academic_Directory_{_stamp()}", "pdf"),
            )

        page, page_size = _parse_pagination(request.query_params)
        paged = _paginate_list(students, page, page_size)
        return Response(
            {
                "school": payload["school"],
                "sort_mode": payload["sort_mode"],
                "count": paged["count"],
                "total_pages": paged["total_pages"],
                "current_page": paged["current_page"],
                "page_size": paged["page_size"],
                "results": paged["items"],
            },
            status=status.HTTP_200_OK,
        )


class StudentAcademicRecordDetailView(APIView):
    """
    GET /api/v1/reports/student-academic-records/<student_id>/
    Returns Enrollment & Class Load Slip + Multi-Year Academic History (SF10-aligned)
    with PDF, CSV, and Excel (.xlsx) download support.
    """

    permission_classes = [IsTeacherOrLeader]
    renderer_classes = EXPORT_RENDERERS

    def get(self, request, student_id: int):
        sy_id = _parse_opt_pos_int(request.query_params.get("school_year_id"), "school_year_id")
        semester = str(request.query_params.get("semester") or "ALL").strip().upper()
        history_order = str(request.query_params.get("history_order") or "asc").strip().lower()
        section_mode = str(request.query_params.get("section") or "full").strip().lower()
        if section_mode not in ("full", "slip", "history"):
            section_mode = "full"
        export_fmt = _parse_export_format(request.query_params)

        payload = get_student_academic_record(
            user=request.user,
            student_id=student_id,
            school_year_id=sy_id,
            semester=semester,
            history_order=history_order,
            request=request,
        )

        if export_fmt != "json":
            stu = payload["student"]
            record_audit_log(
                request=request,
                table_name="deped_reports",
                record_id=student_id,
                action="EXPORT",
                new_data={
                    "report": "student_academic_record",
                    "section": section_mode,
                    "format": export_fmt,
                    "lrn": stu["lrn"],
                },
            )
            base_name = f"Academic_Record_{stu['lrn']}_{section_mode}_{_stamp()}"
            if export_fmt == "pdf":
                pdf_bytes = build_student_academic_record_pdf(payload, section_mode=section_mode)
                return build_file_response(
                    pdf_bytes,
                    "application/pdf",
                    safe_download_filename(base_name, "pdf"),
                )

            if section_mode == "slip":
                curr = payload.get("current_enrollment") or {}
                headers = [
                    "#",
                    "Subject Code",
                    "Learning Area / Subject Title",
                    "Subject Type",
                    "Section",
                    "Days & Time / Room",
                    "Subject Teacher",
                ]
                rows = [
                    [
                        s["row_number"],
                        s["subject_code"],
                        s["subject_title"],
                        s["subject_type"],
                        s["section_name"],
                        s["days_time_room"],
                        s["teacher_name"],
                    ]
                    for s in (curr.get("subjects") or [])
                ]
                title = f"Student Enrollment & Class Load Record — {stu['full_name']} (LRN: {stu['lrn']})"
                sub_lines = [
                    f"School: {payload['school'].get('school_name', '')} | {curr.get('school_year_label', '')} | {curr.get('section_label', '')} | Adviser: {curr.get('adviser_name', '')}"
                ]
            else:
                headers = [
                    "#",
                    "School Year & Term",
                    "Grade Level",
                    "Subject Code",
                    "Learning Area / Subject Title",
                    "Section",
                    "Subject Teacher",
                    "Final Remark / Status",
                ]
                rows = []
                row_num = 1
                for grp in payload.get("academic_history") or []:
                    for s in grp.get("subjects") or []:
                        rows.append(
                            [
                                row_num,
                                s.get("school_year_term", grp["group_header"]),
                                grp["grade_level_name"],
                                s["subject_code"],
                                s["subject_title"],
                                s["section_name"],
                                s["teacher_name"],
                                s["final_remark"],
                            ]
                        )
                        row_num += 1
                title = f"Multi-Year Academic History — {stu['full_name']} (LRN: {stu['lrn']})"
                sub_lines = [
                    f"School: {payload['school'].get('school_name', '')} | Terms Logged: {payload['total_terms']} | Printed: {payload['generated_at']}"
                ]

            if export_fmt == "csv":
                return build_file_response(
                    render_csv_bytes(headers, rows),
                    "text/csv; charset=utf-8",
                    safe_download_filename(base_name, "csv"),
                )
            return build_file_response(
                render_xlsx_bytes(
                    sheet_title="Academic Record",
                    title=title,
                    subtitle_lines=sub_lines,
                    headers=headers,
                    rows=rows,
                ),
                XLSX_MIME,
                safe_download_filename(base_name, "xlsx"),
            )

        return Response(payload, status=status.HTTP_200_OK)


class MyAttendanceHistoryView(APIView):
    """
    GET /api/v1/reports/my-attendance-history/
    Feature 2: Complete Personal Attendance History (Start of System Use -> Present)
    for every signed-in user (Teacher, Adviser, Dept Head, Principal, School Admin).
    """

    permission_classes = [IsTeacherOrLeader]
    renderer_classes = EXPORT_RENDERERS

    def get(self, request):
        range_preset = str(request.query_params.get("range_preset") or "all_time").strip()
        sy_id = _parse_opt_pos_int(request.query_params.get("school_year_id"), "school_year_id")
        start_date_raw = request.query_params.get("start_date")
        end_date_raw = request.query_params.get("end_date")
        status_filter = str(request.query_params.get("status") or "ALL").strip()
        export_fmt = _parse_export_format(request.query_params)

        payload = get_personal_attendance_history(
            user=request.user,
            range_preset=range_preset,
            school_year_id=sy_id,
            start_date_raw=start_date_raw,
            end_date_raw=end_date_raw,
            status_filter=status_filter,
            request=request,
        )
        all_records = payload["records"]

        if export_fmt != "json":
            u = payload["user_info"]
            record_audit_log(
                request=request,
                table_name="deped_reports",
                record_id=u.get("teacher_id") or request.user.id,
                action="EXPORT",
                new_data={
                    "report": "my_attendance_history",
                    "format": export_fmt,
                    "count": len(all_records),
                },
            )
            base_name = f"My_Attendance_History_{u.get('employee_id', 'user')}_{_stamp()}"
            if export_fmt == "pdf":
                return build_file_response(
                    build_personal_attendance_pdf(payload),
                    "application/pdf",
                    safe_download_filename(base_name, "pdf"),
                )

            headers = [
                "Date",
                "Day of Week",
                "School Year",
                "Time In",
                "Time Out",
                "Verification Method",
                "Status",
                "Remarks",
            ]
            rows = [
                [
                    r["date"],
                    r["day_of_week"],
                    r["school_year"],
                    r["time_in"],
                    r["time_out"],
                    r["verification_method"],
                    r["status_label"],
                    r["remarks"],
                ]
                for r in all_records
            ]
            if export_fmt == "csv":
                return build_file_response(
                    render_csv_bytes(headers, rows),
                    "text/csv; charset=utf-8",
                    safe_download_filename(base_name, "csv"),
                )
            s = payload["summary"]
            return build_file_response(
                render_xlsx_bytes(
                    sheet_title="My Attendance",
                    title=f"Personal Attendance History — {u['full_name']} ({u['employee_id']})",
                    subtitle_lines=[
                        f"Range: {payload['filters']['date_range_label']} | Status: {payload['filters']['status']}",
                        f"First Recorded: {s['first_recorded_display']} | Days Logged: {s['total_days_logged']} | Present: {s['present_count']} | Late: {s['late_count']} | Absent: {s['absent_count']} | Rate: {s['attendance_rate']}%",
                    ],
                    headers=headers,
                    rows=rows,
                ),
                XLSX_MIME,
                safe_download_filename(base_name, "xlsx"),
            )

        page, page_size = _parse_pagination(request.query_params)
        paged = _paginate_list(all_records, page, page_size)
        return Response(
            {
                "school": payload["school"],
                "user_info": payload["user_info"],
                "filters": payload["filters"],
                "summary": payload["summary"],
                "message": payload.get("message", ""),
                "generated_at": payload["generated_at"],
                "count": paged["count"],
                "total_pages": paged["total_pages"],
                "current_page": paged["current_page"],
                "page_size": paged["page_size"],
                "records": paged["items"],
            },
            status=status.HTTP_200_OK,
        )


class StudentAttendanceHistoryListView(APIView):
    """
    GET /api/v1/reports/student-attendance-history/
    Feature 3 (View 1): All-Students Attendance History (School-Wide / Class-List)
    from start of system use to present, with full-dataset PDF/CSV/Excel downloads.
    """

    permission_classes = [IsTeacherOrLeader]
    renderer_classes = EXPORT_RENDERERS

    def get(self, request):
        view_mode = str(request.query_params.get("view_mode") or "summary").strip().lower()
        range_preset = str(request.query_params.get("range_preset") or "all_time").strip()
        sy_id = _parse_opt_pos_int(request.query_params.get("school_year_id"), "school_year_id")
        gl_id = _parse_opt_pos_int(request.query_params.get("grade_level_id"), "grade_level_id")
        sec_id = _parse_opt_pos_int(request.query_params.get("section_id"), "section_id")
        stu_id = _parse_opt_pos_int(request.query_params.get("student_id"), "student_id")
        month = _parse_opt_pos_int(request.query_params.get("month"), "month")
        year = _parse_opt_pos_int(request.query_params.get("year"), "year")
        quarter = _parse_opt_pos_int(request.query_params.get("quarter"), "quarter")
        start_date_raw = request.query_params.get("start_date")
        end_date_raw = request.query_params.get("end_date")
        status_filter = str(request.query_params.get("status") or "ALL").strip()
        search = str(request.query_params.get("search") or "").strip()[:80]
        sort_mode = str(request.query_params.get("sort_mode") or "az").strip().lower()
        export_fmt = _parse_export_format(request.query_params)

        payload = get_student_attendance_history(
            user=request.user,
            view_mode=view_mode,
            range_preset=range_preset,
            school_year_id=sy_id,
            grade_level_id=gl_id,
            section_id=sec_id,
            student_id=stu_id,
            month=month,
            year=year,
            quarter=quarter,
            start_date_raw=start_date_raw,
            end_date_raw=end_date_raw,
            status_filter=status_filter,
            search=search,
            sort_mode=sort_mode,
            request=request,
        )

        effective_mode = payload["view_mode"]
        active_list = (
            payload["daily_logs"] if effective_mode == "daily" else payload["student_summaries"]
        )

        if export_fmt != "json":
            record_audit_log(
                request=request,
                table_name="deped_reports",
                record_id=sec_id or 0,
                action="EXPORT",
                new_data={
                    "report": "student_attendance_history",
                    "view_mode": effective_mode,
                    "format": export_fmt,
                    "count": len(active_list),
                },
            )
            base_name = f"Student_Attendance_History_{effective_mode}_{_stamp()}"
            if export_fmt == "pdf":
                return build_file_response(
                    build_student_attendance_history_pdf(payload),
                    "application/pdf",
                    safe_download_filename(base_name, "pdf"),
                )

            if effective_mode == "daily":
                headers = [
                    "Date",
                    "Day",
                    "School Year",
                    "LRN",
                    "Student Full Name",
                    "Sex",
                    "Grade & Section",
                    "Time In",
                    "Status",
                    "Recorded By",
                    "Remarks",
                ]
                rows = [
                    [
                        r["date"],
                        r["day_of_week"],
                        r["school_year_label"],
                        r["lrn"],
                        r["full_name"],
                        r["sex"],
                        r["section_label"],
                        r["time_in"],
                        r["status_label"],
                        r["recorded_by"],
                        r["remarks"],
                    ]
                    for r in payload["daily_logs"]
                ]
            else:
                headers = [
                    "LRN",
                    "Student Full Name",
                    "Sex",
                    "Grade & Section",
                    "School Year",
                    "Homeroom Adviser",
                    "First Recorded Date",
                    "Total Days Logged",
                    "Present",
                    "Late",
                    "Absent",
                    "Excused",
                    "Attendance Rate (%)",
                ]
                rows = [
                    [
                        r["lrn"],
                        r["full_name"],
                        r["sex"],
                        r["section_label"],
                        r["school_year_label"],
                        r["adviser_name"],
                        r["first_recorded_date"] or "—",
                        r["total_days"],
                        r["present_count"],
                        r["late_count"],
                        r["absent_count"],
                        r["excused_count"],
                        r["attendance_rate"],
                    ]
                    for r in payload["student_summaries"]
                ]

            if export_fmt == "csv":
                return build_file_response(
                    render_csv_bytes(headers, rows),
                    "text/csv; charset=utf-8",
                    safe_download_filename(base_name, "csv"),
                )
            f = payload["filters"]
            s = payload["summary"]
            return build_file_response(
                render_xlsx_bytes(
                    sheet_title="Student Attendance",
                    title=f"{payload['school'].get('school_name') or 'AttendSure'} — Student Attendance History",
                    subtitle_lines=[
                        f"Section: {f['section_label']} | Period: {f['date_range_label']} | Status: {f['status']}",
                        f"Students: {s['total_students']} | Logs: {s['total_logs']} | Present: {s['present_count']} | Late: {s['late_count']} | Absent: {s['absent_count']} | Excused: {s['excused_count']} | Rate: {s['attendance_rate']}%",
                    ],
                    headers=headers,
                    rows=rows,
                ),
                XLSX_MIME,
                safe_download_filename(base_name, "xlsx"),
            )

        page, page_size = _parse_pagination(request.query_params)
        paged = _paginate_list(active_list, page, page_size)
        return Response(
            {
                "school": payload["school"],
                "view_mode": effective_mode,
                "filters": payload["filters"],
                "summary": payload["summary"],
                "signatories": payload["signatories"],
                "generated_at": payload["generated_at"],
                "count": paged["count"],
                "total_pages": paged["total_pages"],
                "current_page": paged["current_page"],
                "page_size": paged["page_size"],
                "student_summaries": paged["items"] if effective_mode == "summary" else [],
                "daily_logs": paged["items"] if effective_mode == "daily" else [],
            },
            status=status.HTTP_200_OK,
        )


class StudentAttendanceTimelineView(APIView):
    """
    GET /api/v1/reports/student-attendance-history/<student_id>/
    Feature 3 (View 2): Individual Student Full Attendance Timeline (Start -> Present),
    grouped by School Year / Month with PDF, CSV, and Excel (.xlsx) download support.
    """

    permission_classes = [IsTeacherOrLeader]
    renderer_classes = EXPORT_RENDERERS

    def get(self, request, student_id: int):
        sy_id = _parse_opt_pos_int(request.query_params.get("school_year_id"), "school_year_id")
        start_date_raw = request.query_params.get("start_date")
        end_date_raw = request.query_params.get("end_date")
        status_filter = str(request.query_params.get("status") or "ALL").strip()
        export_fmt = _parse_export_format(request.query_params)

        payload = get_student_individual_attendance_timeline(
            user=request.user,
            student_id=student_id,
            school_year_id=sy_id,
            start_date_raw=start_date_raw,
            end_date_raw=end_date_raw,
            status_filter=status_filter,
            request=request,
        )

        if export_fmt != "json":
            stu = payload["student"]
            record_audit_log(
                request=request,
                table_name="deped_reports",
                record_id=student_id,
                action="EXPORT",
                new_data={
                    "report": "student_attendance_timeline",
                    "format": export_fmt,
                    "lrn": stu["lrn"],
                    "count": len(payload["records"]),
                },
            )
            base_name = f"Student_Attendance_Timeline_{stu['lrn']}_{_stamp()}"
            if export_fmt == "pdf":
                return build_file_response(
                    build_student_timeline_pdf(payload),
                    "application/pdf",
                    safe_download_filename(base_name, "pdf"),
                )

            headers = [
                "Date",
                "Day of Week",
                "School Year",
                "Grade & Section",
                "Time In",
                "Status",
                "Recorded By",
                "Remarks",
            ]
            rows = [
                [
                    r["date"],
                    r["day_of_week"],
                    r["school_year_label"],
                    r["section_label"],
                    r["time_in"],
                    r["status_label"],
                    r["recorded_by"],
                    r["remarks"],
                ]
                for r in payload["records"]
            ]
            if export_fmt == "csv":
                return build_file_response(
                    render_csv_bytes(headers, rows),
                    "text/csv; charset=utf-8",
                    safe_download_filename(base_name, "csv"),
                )
            s = payload["summary"]
            return build_file_response(
                render_xlsx_bytes(
                    sheet_title="Attendance Timeline",
                    title=f"Student Attendance Timeline — {stu['full_name']} (LRN: {stu['lrn']})",
                    subtitle_lines=[
                        f"Section: {stu['section_label']} | Adviser: {stu['adviser_name']} | Range: {payload['filters']['date_range_label']}",
                        f"Present: {s['present_count']} | Late: {s['late_count']} | Absent: {s['absent_count']} | Excused: {s['excused_count']} | Rate: {s['attendance_rate']}%",
                    ],
                    headers=headers,
                    rows=rows,
                ),
                XLSX_MIME,
                safe_download_filename(base_name, "xlsx"),
            )

        return Response(payload, status=status.HTTP_200_OK)
