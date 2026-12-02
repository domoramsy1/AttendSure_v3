# AttendSure Backend - School Impact Summary Read Selector
# File: D:\AttendSure_V3\backend\apps\reports\query_selectors\impact.py

from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import AuditLog, TeacherProfile
from apps.attendance.models import ClassAttendance, DailyAttendance
from apps.campus.models import (
    LoafingIncident,
    TeacherDailyAttendance,
    TeacherLocationPing,
)
from apps.school.models import ClassPeriod, Section
from apps.students.models import ACTIVE_ENROLLMENT_STATUSES, Enrollment, Student
from common.time_utils import local_day_bounds, local_month_bounds


def get_sdg_impact_summary() -> dict:
    """Computes live school attendance metrics and clearly marked estimated savings projections."""
    today = timezone.localdate()
    today_start, today_end = local_day_bounds(today)
    month_start, _ = local_month_bounds(today.year, today.month)

    active_students_qs = Student.objects.filter(is_active=True)
    total_students = active_students_qs.count()
    guardian_contacts_recorded = active_students_qs.exclude(
        guardian_contact=""
    ).count()
    guardian_coverage = (
        round((guardian_contacts_recorded / total_students) * 100, 1)
        if total_students
        else 0.0
    )

    male_q = Q(gender__iexact="M") | Q(gender__iexact="Male")
    female_q = Q(gender__iexact="F") | Q(gender__iexact="Female")
    male_learners = active_students_qs.filter(male_q).count()
    female_learners = active_students_qs.filter(female_q).count()

    present_today_qs = DailyAttendance.objects.filter(
        attendance_date=today, status__in=["PRESENT", "LATE"]
    ).select_related("enrollment__student")
    male_present_today = (
        present_today_qs.filter(
            Q(enrollment__student__gender__iexact="M")
            | Q(enrollment__student__gender__iexact="Male")
        )
        .values("enrollment__student_id")
        .distinct()
        .count()
    )
    female_present_today = (
        present_today_qs.filter(
            Q(enrollment__student__gender__iexact="F")
            | Q(enrollment__student__gender__iexact="Female")
        )
        .values("enrollment__student_id")
        .distinct()
        .count()
    )
    total_present_today = (
        present_today_qs.values("enrollment__student_id").distinct().count()
    )

    male_rate_today = (
        round((male_present_today / male_learners) * 100, 1) if male_learners else 0.0
    )
    female_rate_today = (
        round((female_present_today / female_learners) * 100, 1)
        if female_learners
        else 0.0
    )
    overall_rate_today = (
        round((total_present_today / total_students) * 100, 1)
        if total_students
        else 0.0
    )
    gender_parity_index = (
        round(female_rate_today / male_rate_today, 2) if male_rate_today > 0 else 1.0
    )

    cct_monitored = (
        Enrollment.objects.filter(
            status__in=ACTIVE_ENROLLMENT_STATUSES,
            student__is_active=True,
            is_cct_recipient=True,
        )
        .values("student_id")
        .distinct()
        .count()
    )

    total_qr_scans = ClassAttendance.objects.count()
    total_daily_records = DailyAttendance.objects.count()
    active_sections = Section.objects.filter(is_active=True).count()
    active_schedules = ClassPeriod.objects.filter(is_active=True).count()
    active_teachers = TeacherProfile.objects.filter(user__is_active=True).count()

    teachers_gps_today = len(
        set(
            TeacherDailyAttendance.objects.filter(
                attendance_date=today, time_in__isnull=False
            ).values_list("teacher_id", flat=True)
        )
        | set(
            TeacherLocationPing.objects.filter(
                recorded_at__gte=today_start,
                recorded_at__lt=today_end,
                zone_status="INSIDE",
            ).values_list("teacher_id", flat=True)
        )
    )
    audit_logs_month = AuditLog.objects.filter(created_at__gte=month_start).count()
    open_loafing = LoafingIncident.objects.filter(status="OPEN").count()
    resolved_loafing = LoafingIncident.objects.exclude(status="OPEN").count()

    paper_sheets_saved = (
        (total_qr_scans // 25)
        + (total_daily_records // 20)
        + (active_sections * 24)
        + (active_teachers * 4)
    )
    paper_co2_kg = round(paper_sheets_saved * 0.005, 1)
    hardware_ewaste_avoided_kg = 18.5 if total_students > 0 else 0.0
    estimated_co2_reduced_kg = round(
        paper_co2_kg + (150.0 if total_students > 0 else 0.0), 1
    )
    estimated_trees_saved = round(paper_sheets_saved / 8333.0, 2)
    teacher_hours_saved_monthly = round(active_teachers * 4.0, 1)
    estimated_annual_savings_usd = int(3200 + (active_sections * 45))
    estimated_annual_savings_php = int(estimated_annual_savings_usd * 56)

    return {
        "status": "success",
        "estimation_notes": {
            "contains_estimates": True,
            "summary": (
                "Attendance counts, gender parity, SARDO flags, GPS check-ins, and audit logs "
                "come directly from the live school database. Time, cost, paper, e-waste, and "
                "carbon savings are clearly marked estimates based on planning assumptions."
            ),
            "assumptions": {
                "teacher_hours_saved_monthly": (
                    "Estimated at 4.0 clerical hours saved per active teacher each month on attendance roll-ups and forms."
                ),
                "zero_hardware_capex_saved_usd": (
                    "Estimated USD 5,500 one-time hardware purchase avoided by using existing cameras and teacher phones (about PHP 308,000 at PHP 56/USD)."
                ),
                "paper_sheets_saved": (
                    "Estimated from (QR scans / 25) + (daily attendance records / 20) + (24 sheets per active section) + (4 sheets per active teacher)."
                ),
                "estimated_trees_saved": "Estimated at 1 tree per 8,333 sheets of paper saved.",
                "estimated_co2_reduced_kg": (
                    "Estimated at 0.005 kg CO2e per sheet saved plus 150.0 kg baseline avoided hardware manufacturing emissions when students are active."
                ),
                "hardware_ewaste_avoided_kg": (
                    "Estimated 18.5 kg hardware e-waste avoided by running software-only attendance when students are active."
                ),
                "estimated_annual_savings_php": (
                    "Estimated at (USD 3,200 baseline + USD 45 per active section) multiplied by PHP 56/USD."
                ),
            },
        },
        "metrics": {
            "total_active_students": total_students,
            "guardian_contacts_recorded": guardian_contacts_recorded,
            "guardian_contact_coverage_percent": guardian_coverage,
            "active_sections": active_sections,
            "active_schedules": active_schedules,
            "open_loafing_incidents": open_loafing,
            "resolved_loafing_incidents": resolved_loafing,
        },
        "sdg_metrics": {
            "sdg_4_quality_education": {
                "is_estimated": False,
                "verified_classroom_qr_scans": total_qr_scans,
                "daily_attendance_records": total_daily_records,
                "attendance_rate_today": overall_rate_today,
                "active_sections_monitored": active_sections,
                "guardian_contact_coverage_percent": guardian_coverage,
            },
            "sdg_5_and_10_equality_and_inclusion": {
                "is_estimated": False,
                "male_learners": male_learners,
                "female_learners": female_learners,
                "male_attendance_rate_today": male_rate_today,
                "female_attendance_rate_today": female_rate_today,
                "gender_parity_index": gender_parity_index,
                "cct_4ps_beneficiaries_monitored": cct_monitored,
            },
            "sdg_8_decent_work": {
                "is_estimated": True,
                "estimated_fields": [
                    "teacher_hours_saved_monthly",
                    "zero_hardware_capex_saved_usd",
                ],
                "estimation_note": (
                    "Estimated projection: assumes 4.0 clerical hours saved per active teacher each month "
                    "and USD 5,500 in avoided hardware spending. Active class schedules are live counts."
                ),
                "teacher_hours_saved_monthly": teacher_hours_saved_monthly,
                "active_schedules": active_schedules,
                "automated_forms_ready": [
                    "SF1",
                    "SF2",
                    "SF4",
                    "CSC Form 48",
                    "Ed-Fi v6.0",
                ],
                "zero_hardware_capex_saved_usd": 5500,
            },
            "sdg_12_and_13_climate_and_sustainability": {
                "is_estimated": True,
                "estimated_fields": [
                    "paper_sheets_saved",
                    "estimated_trees_saved",
                    "estimated_co2_reduced_kg",
                    "hardware_ewaste_avoided_kg",
                    "estimated_annual_savings_php",
                    "estimated_annual_savings_usd",
                ],
                "estimation_note": (
                    "Estimated projection derived from live QR scan totals, active sections, and active teachers "
                    "using standard paper, CO2e, e-waste, and cost-avoidance planning formulas."
                ),
                "paper_sheets_saved": paper_sheets_saved,
                "estimated_trees_saved": estimated_trees_saved,
                "estimated_co2_reduced_kg": estimated_co2_reduced_kg,
                "hardware_ewaste_avoided_kg": hardware_ewaste_avoided_kg,
                "estimated_annual_savings_php": estimated_annual_savings_php,
                "estimated_annual_savings_usd": estimated_annual_savings_usd,
            },
            "sdg_16_accountable_institutions": {
                "is_estimated": False,
                "teachers_face_gps_verified_today": teachers_gps_today,
                "total_active_teachers": active_teachers,
                "tamper_evident_audit_logs_this_month": audit_logs_month,
                "open_loafing_incidents": open_loafing,
                "resolved_loafing_incidents": resolved_loafing,
            },
        },
        "sdg_alignment": {
            "goal_4": "Quality Education — Real-time camera QR attendance and 30-day dropout early-warning scoring",
            "goal_5": "Gender Equality — Live sex-disaggregated attendance parity and equity monitoring",
            "goal_8": "Decent Work — Eliminates manual attendance roll-ups and automates official school forms",
            "goal_12_13": "Climate Action — Software-only setup avoiding hardware e-waste and paper registers",
            "goal_16": "Strong Institutions — Audit logs, GPS boundary monitoring, and Ed-Fi v6 open standards",
        },
    }
