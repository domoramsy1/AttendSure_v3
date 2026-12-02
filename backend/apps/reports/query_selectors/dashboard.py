# AttendSure Backend - Dashboard & System Status Read Selectors
# File: D:\AttendSure_V3\backend\apps\reports\query_selectors\dashboard.py

import time as time_module

from django.core.cache import cache
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import TeacherProfile
from apps.accounts.selectors import (
    get_teacher_enrollment_ids,
    resolve_teacher_for_user,
)
from apps.attendance.models import ClassAttendance, DailyAttendance, ExitPass
from apps.campus.models import (
    CampusBoundary,
    LoafingIncident,
    TeacherDailyAttendance,
    TeacherLocationPing,
)
from apps.school.selectors import format_section_label
from apps.students.models import Student
from common.cache_utils import get_cache_version, get_or_compute_cached, request_cache_host
from common.media import build_media_url
from common.permissions import is_school_leader
from common.time_utils import format_time_12h, local_day_bounds


def get_dashboard_overview(*, user, request=None) -> dict:
    started = time_module.perf_counter()
    leader = is_school_leader(user)
    today = timezone.localdate()
    ver_att = get_cache_version("attendance")
    ver_campus = get_cache_version("campus")
    ver_school = get_cache_version("school")
    host_key = request_cache_host(request)
    scope_part = "leader" if leader else f"teacher:{user.id}"
    cache_key = (
        f"dashboard:{scope_part}:a{ver_att}:c{ver_campus}:s{ver_school}:{today}:{host_key}"
    )

    def _compute() -> dict:
        return _compute_dashboard_overview(user=user, leader=leader, request=request, started=started)

    cached = get_or_compute_cached(cache_key, _compute, timeout=15)
    result = dict(cached)
    analytics = dict(result.get("analytics") or {})
    analytics["average_latency_ms"] = max(1, round((time_module.perf_counter() - started) * 1000))
    result["analytics"] = analytics
    return result


def _compute_dashboard_overview(*, user, leader: bool, request=None, started: float) -> dict:
    today = timezone.localdate()
    today_start, today_end = local_day_bounds(today)
    now = timezone.now()

    if leader:
        total_students = Student.objects.filter(is_active=True).count()
        present_ids = set(
            DailyAttendance.objects.filter(
                attendance_date=today, status__in=["PRESENT", "LATE"]
            ).values_list("enrollment__student_id", flat=True)
        )
        cutting_count = LoafingIncident.objects.filter(
            incident_type="STUDENT_CUTTING_CLASS",
            detected_at__gte=today_start,
            detected_at__lt=today_end,
        ).count()
        open_loafing_incidents = LoafingIncident.objects.filter(status="OPEN").count()
        total_teachers = TeacherProfile.objects.filter(user__is_active=True).count()

        timed_out_ids = set(
            TeacherDailyAttendance.objects.filter(
                attendance_date=today, time_out__isnull=False
            ).values_list("teacher_id", flat=True)
        )
        checked_in_ids = set(
            TeacherDailyAttendance.objects.filter(
                attendance_date=today, time_in__isnull=False, time_out__isnull=True
            ).values_list("teacher_id", flat=True)
        )
        inside_ping_ids = set(
            TeacherLocationPing.objects.filter(
                recorded_at__gte=today_start,
                recorded_at__lt=today_end,
                zone_status="INSIDE",
            ).values_list("teacher_id", flat=True)
        )
        teachers_on_duty = len((checked_in_ids | inside_ping_ids) - timed_out_ids)

        active_exit_passes = ExitPass.objects.filter(
            is_cancelled=False, returned_at__isnull=True, valid_until__gte=now
        ).count()
        recent_qs = ClassAttendance.objects.filter(attendance_date=today)
    else:
        teacher = resolve_teacher_for_user(user)
        enrollment_ids = get_teacher_enrollment_ids(teacher)
        total_students = len(enrollment_ids)
        present_ids = set(
            DailyAttendance.objects.filter(
                attendance_date=today,
                enrollment_id__in=enrollment_ids,
                status__in=["PRESENT", "LATE"],
            ).values_list("enrollment__student_id", flat=True)
        )
        cutting_count = LoafingIncident.objects.filter(
            incident_type="STUDENT_CUTTING_CLASS",
            enrollment_id__in=enrollment_ids,
            detected_at__gte=today_start,
            detected_at__lt=today_end,
        ).count()
        open_loafing_incidents = (
            LoafingIncident.objects.filter(status="OPEN")
            .filter(Q(teacher=teacher) | Q(enrollment_id__in=enrollment_ids))
            .count()
            if teacher
            else 0
        )
        total_teachers = 1 if teacher else 0
        has_timed_out_today = bool(
            teacher
            and TeacherDailyAttendance.objects.filter(
                teacher=teacher, attendance_date=today, time_out__isnull=False
            ).exists()
        )
        teachers_on_duty = int(
            bool(
                teacher
                and not has_timed_out_today
                and (
                    TeacherDailyAttendance.objects.filter(
                        teacher=teacher,
                        attendance_date=today,
                        time_in__isnull=False,
                        time_out__isnull=True,
                    ).exists()
                    or TeacherLocationPing.objects.filter(
                        teacher=teacher,
                        recorded_at__gte=today_start,
                        recorded_at__lt=today_end,
                        zone_status="INSIDE",
                    ).exists()
                )
            )
        )
        active_exit_passes = (
            ExitPass.objects.filter(
                is_cancelled=False, returned_at__isnull=True, valid_until__gte=now
            )
            .filter(Q(teacher=teacher) | Q(enrollment_id__in=enrollment_ids))
            .count()
            if teacher
            else 0
        )
        recent_qs = ClassAttendance.objects.filter(
            attendance_date=today, enrollment_id__in=enrollment_ids
        )

    hour_map: dict[int, int] = {}
    for scanned_ts in recent_qs.values_list("scanned_at", flat=True):
        if scanned_ts is not None:
            local_hr = timezone.localtime(scanned_ts).hour
            hour_map[local_hr] = hour_map.get(local_hr, 0) + 1
    peak = max(hour_map.values(), default=1) or 1
    hourly_scans = [
        {
            "hour": f"{h % 12 or 12} {'AM' if h < 12 else 'PM'}",
            "count": hour_map.get(h, 0),
            "height": round((hour_map.get(h, 0) / peak) * 100),
            "is_peak": hour_map.get(h, 0) == peak and hour_map.get(h, 0) > 0,
        }
        for h in range(6, 18)
    ]

    recent_logs = list(
        recent_qs.select_related(
            "enrollment__student",
            "class_period__subject",
            "class_period__section",
            "class_period__section__grade_level",
        ).order_by("-scanned_at")[:6]
    )
    recent_scans = [
        {
            "id": item.id,
            "person_name": item.enrollment.student.full_name,
            "photo_url": build_media_url(item.enrollment.student.photo, request),
            "status": item.status,
            "subject_code": item.class_period.subject.code
            if (item.class_period and item.class_period.subject)
            else "CLASS",
            "grade_section": format_section_label(
                item.class_period.section.grade_level.code
                if (
                    item.class_period
                    and item.class_period.section
                    and item.class_period.section.grade_level
                )
                else "",
                item.class_period.section.name
                if (item.class_period and item.class_period.section)
                else "",
            ),
            "scan_time": format_time_12h(item.scanned_at, include_seconds=True),
        }
        for item in recent_logs
    ]

    present_count = len(present_ids)
    return {
        "total_students": total_students,
        "students_present": present_count,
        "students_on_campus": present_count,
        "students_absent": max(0, total_students - present_count),
        "students_cutting": cutting_count,
        "attendance_rate": round((present_count / total_students) * 100, 1)
        if total_students
        else 0.0,
        "teachers_on_duty": teachers_on_duty,
        "total_teachers": total_teachers,
        "classroom_scans_today": sum(hour_map.values()),
        "open_loafing_incidents": open_loafing_incidents,
        "active_exit_passes": active_exit_passes,
        "hourly_scans": hourly_scans,
        "recent_scans": recent_scans,
        "analytics": {
            "average_latency_ms": max(
                1, round((time_module.perf_counter() - started) * 1000)
            )
        },
        "database": {"status": "CONNECTED"},
    }


def get_system_status() -> dict:
    """Returns 100% live database operational metrics (cached 10s, zero mock numbers)."""
    cache_key = "reports:system_status"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    today = timezone.localdate()
    today_start, today_end = local_day_bounds(today)
    now = timezone.now()
    boundary = (
        CampusBoundary.objects.filter(is_active=True)
        .only("campus_name", "radius_meters")
        .first()
    )

    active_scanners_today = (
        ClassAttendance.objects.filter(attendance_date=today)
        .values("recorded_by_id")
        .distinct()
        .count()
    )
    total_class_teachers = TeacherProfile.objects.filter(
        user__is_active=True, can_handle_classes=True
    ).count()
    timed_out_ids = set(
        TeacherDailyAttendance.objects.filter(
            attendance_date=today, time_out__isnull=False
        ).values_list("teacher_id", flat=True)
    )
    online_teachers_today = len(
        (
            set(
                TeacherDailyAttendance.objects.filter(
                    attendance_date=today, time_in__isnull=False, time_out__isnull=True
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
        - timed_out_ids
    )
    open_loafing = LoafingIncident.objects.filter(status="OPEN").count()
    active_exit_passes = ExitPass.objects.filter(
        is_cancelled=False, returned_at__isnull=True, valid_until__gte=now
    ).count()
    active_teachers_count = TeacherProfile.objects.filter(user__is_active=True).count()

    data = {
        "architecture": "PURE_SOFTWARE",
        "status": "ONLINE",
        "active_scanners_today": active_scanners_today,
        "total_class_teachers": total_class_teachers,
        "online_teachers_today": online_teachers_today,
        "online_teachers": online_teachers_today,
        "teachers_timed_in": online_teachers_today,
        "open_loafing_incidents": open_loafing,
        "active_exit_passes": active_exit_passes,
        "active_students": Student.objects.filter(is_active=True).count(),
        "active_teachers": active_teachers_count,
        "total_teachers": active_teachers_count,
        "campus_name": boundary.campus_name if boundary else "Main Campus",
        "campus_radius_meters": boundary.radius_meters if boundary else 150,
    }
    cache.set(cache_key, data, timeout=10)
    return data
