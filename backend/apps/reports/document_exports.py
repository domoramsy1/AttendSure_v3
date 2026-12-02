# AttendSure Backend - Official DepEd PDF, Excel (.xlsx) & CSV Document Exporters (Barrel)
# File: D:\AttendSure_V3\backend\apps\reports\document_exports.py

"""
Re-export entry point for all official PDF, Excel (.xlsx), and CSV document exporters.
Implementation is organized into focused modules under `apps/reports/exports/`.
"""

from .exports import (
    BORDER_HEX,
    NAVY_HEX,
    SAFE_FILENAME_RE,
    SLATE_BG_HEX,
    _DANGER_BG_HEX,
    _DANGER_HEX,
    _INFO_HEX,
    _NumberedCanvas,
    _STRIPE_BG_HEX,
    _SUCCESS_BG_HEX,
    _SUCCESS_HEX,
    _WARNING_BG_HEX,
    _WARNING_HEX,
    _XML_CTRL_RE,
    _append_deped_header,
    _append_report_signatory_block,
    _append_signatory_block,
    _make_pdf_styles,
    _p,
    _p_safe,
    _p_safe_colored_bold,
    _p_safe_two_lines,
    _resolve_local_logo_path,
    _safe_pdf_text,
    _school_header_subtitle,
    build_bulk_academic_directory_pdf,
    build_file_response,
    build_loafing_incident_report_pdf,
    build_personal_attendance_pdf,
    build_sardo_risk_list_pdf,
    build_student_academic_record_pdf,
    build_student_attendance_history_pdf,
    build_student_timeline_pdf,
    render_csv_bytes,
    render_xlsx_bytes,
    safe_download_filename,
)

__all__ = [
    "BORDER_HEX",
    "NAVY_HEX",
    "SAFE_FILENAME_RE",
    "SLATE_BG_HEX",
    "build_bulk_academic_directory_pdf",
    "build_file_response",
    "build_loafing_incident_report_pdf",
    "build_personal_attendance_pdf",
    "build_sardo_risk_list_pdf",
    "build_student_academic_record_pdf",
    "build_student_attendance_history_pdf",
    "build_student_timeline_pdf",
    "render_csv_bytes",
    "render_xlsx_bytes",
    "safe_download_filename",
]
