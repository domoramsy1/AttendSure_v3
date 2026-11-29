// AttendSure Web - Full Personal Attendance History (Start of System Use -> Present)
// File: D:\AttendSure_V3\web\src\components\tabs\MyAttendanceHistoryPage.tsx

import React, { useCallback, useEffect, useRef, useState } from 'react';
import apiClient from '../../api/client';
import { API_ROUTES, extractApiError } from '../../api/routes';
import { useTheme } from '../../context/ThemeContext';
import { useSchool } from '../../context/SchoolContext';
import { useAlert } from '../../context/AlertContext';
import { isSafeImageUrl } from '../../theme/tokens';
import { downloadAuthenticatedExport } from '../../utils/downloadExport';
import { StatsCard } from '../common/StatsCard';
import { StatusBadge } from '../common/StatusBadge';
import { Pagination, ALL_ROWS_SIZE } from '../common/Pagination';
import {
  AlertCircle,
  Calendar,
  CheckCircle2,
  Clock,
  Download,
  FileSpreadsheet,
  FileText,
  Loader2,
  Percent,
  Printer,
  XCircle,
} from 'lucide-react';

interface PersonalAttendanceRow {
  id: number;
  date: string;
  date_display: string;
  day_of_week: string;
  school_year: string;
  time_in: string;
  time_out: string;
  verification_method: string;
  status: string;
  status_label: string;
  is_early_out: boolean;
  remarks: string;
}

interface PersonalAttendanceResponse {
  school: {
    school_id: string;
    school_name: string;
    region: string;
    division: string;
    school_logo?: string | null;
    left_logo?: string | null;
    principal_name?: string;
    principal_title?: string;
  };
  user_info: {
    full_name: string;
    employee_id: string;
    role: string;
    position: string;
    department: string;
    has_teacher_profile: boolean;
  };
  filters: {
    range_preset: string;
    date_range_label: string;
    start_date: string;
    end_date: string;
    status: string;
  };
  summary: {
    first_recorded_date: string | null;
    first_recorded_display: string;
    total_days_logged: number;
    present_count: number;
    late_count: number;
    absent_count: number;
    on_leave_count: number;
    early_out_count: number;
    attendance_rate: number;
  };
  message?: string;
  generated_at: string;
  count: number;
  total_pages: number;
  current_page: number;
  page_size: number;
  records: PersonalAttendanceRow[];
}

const RANGE_PRESETS = [
  { id: 'all_time', label: 'All Time (Start → Today)' },
  { id: 'current_sy', label: 'Current School Year' },
  { id: 'this_month', label: 'This Month' },
  { id: 'custom', label: 'Custom Date Range' },
];

const STATUS_OPTIONS = [
  { value: 'ALL', label: 'All Statuses' },
  { value: 'PRESENT', label: 'Present' },
  { value: 'LATE', label: 'Late' },
  { value: 'ABSENT', label: 'Absent' },
  { value: 'ON_LEAVE', label: 'On Leave' },
  { value: 'EARLY_OUT', label: 'Early Out' },
];

export const MyAttendanceHistoryPage: React.FC = () => {
  const { tokens, brand, fonts, ui } = useTheme();
  const { school: schoolCtx } = useSchool();
  const { showAlert } = useAlert();

  const [rangePreset, setRangePreset] = useState<string>('all_time');
  const [startDate, setStartDate] = useState<string>('');
  const [endDate, setEndDate] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [currentPage, setCurrentPage] = useState<number>(1);
  const [pageSize, setPageSize] = useState<number>(25);

  const [data, setData] = useState<PersonalAttendanceResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [exportingFormat, setExportingFormat] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);

  const buildFilterParams = useCallback((): Record<string, string | number> => {
    const params: Record<string, string | number> = {
      range_preset: rangePreset,
      status: statusFilter,
    };
    if (rangePreset === 'custom') {
      if (startDate) params.start_date = startDate;
      if (endDate) params.end_date = endDate;
    }
    return params;
  }, [rangePreset, startDate, endDate, statusFilter]);

  const loadHistory = useCallback(async () => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setLoading(true);
    setError(null);

    try {
      const isAll = pageSize >= ALL_ROWS_SIZE;
      const res = await apiClient.get<PersonalAttendanceResponse>(
        API_ROUTES.reports.myAttendanceHistory,
        {
          params: {
            ...buildFilterParams(),
            page: isAll ? 1 : currentPage,
            page_size: isAll ? 'ALL' : pageSize,
            nocache: 1,
          },
          signal: controller.signal,
        }
      );
      if (controller.signal.aborted) return;
      setData(res.data);
    } catch (err: unknown) {
      const anyErr = err as { name?: string; code?: string };
      if (controller.signal.aborted || anyErr?.name === 'CanceledError' || anyErr?.code === 'ERR_CANCELED') {
        return;
      }
      setError(extractApiError(err, 'Could not load your attendance history.'));
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }, [buildFilterParams, currentPage, pageSize]);

  useEffect(() => {
    void loadHistory();
    return () => abortRef.current?.abort();
  }, [loadHistory]);

  const handleExport = async (fmt: 'pdf' | 'csv' | 'xlsx') => {
    setExportingFormat(fmt);
    try {
      await downloadAuthenticatedExport({
        url: API_ROUTES.reports.myAttendanceHistory,
        params: { ...buildFilterParams(), export_format: fmt },
        fallbackFilename: `My_Attendance_History.${fmt}`,
      });
    } catch (err) {
      showAlert({ title: 'Download Failed', message: extractApiError(err), type: 'error' });
    } finally {
      setExportingFormat(null);
    }
  };

  const summary = data?.summary;
  const userInfo = data?.user_info;
  const schoolLogo =
    (isSafeImageUrl(data?.school?.school_logo) && data?.school?.school_logo) ||
    (isSafeImageUrl(schoolCtx.school_logo) && schoolCtx.school_logo) ||
    (isSafeImageUrl(schoolCtx.left_logo) && schoolCtx.left_logo) ||
    null;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14, padding: 'clamp(12px, 2vw, 20px)' }}>
      {/* Filter & Export Controls (Hidden when printing) */}
      <div
        className="no-print"
        style={{
          ...ui.card,
          padding: '12px 16px',
          display: 'flex',
          flexDirection: 'column',
          gap: 10,
        }}
      >
        <div
          style={{
            display: 'flex',
            flexWrap: 'wrap',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: 10,
          }}
        >
          <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 8 }}>
            {RANGE_PRESETS.map((preset) => {
              const active = rangePreset === preset.id;
              return (
                <button
                  key={preset.id}
                  type="button"
                  onClick={() => {
                    setRangePreset(preset.id);
                    setCurrentPage(1);
                  }}
                  style={{
                    ...ui.btnSecondary,
                    backgroundColor: active ? brand.buttonBg : tokens.bgSurfaceSubtle,
                    color: active ? tokens.onPrimary : tokens.textPrimary,
                    borderColor: active ? brand.buttonBg : tokens.borderStrong,
                  }}
                >
                  {preset.label}
                </button>
              );
            })}

            <select
              aria-label="Filter personal attendance by status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setCurrentPage(1);
              }}
              style={{ ...ui.input, width: 'auto', minWidth: 145, padding: '6px 10px', fontSize: fonts.size.sm, fontWeight: 600 }}
            >
              {STATUS_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 8 }}>
            <button
              type="button"
              onClick={() => window.print()}
              disabled={loading || !data}
              style={{ ...ui.btnSecondary, borderColor: brand.primary, color: brand.primary }}
            >
              <Printer size={14} />
              <span>Print</span>
            </button>
            <button
              type="button"
              onClick={() => void handleExport('pdf')}
              disabled={loading || exportingFormat !== null}
              style={ui.btnPrimary}
            >
              {exportingFormat === 'pdf' ? <Loader2 size={14} className="animate-spin" /> : <FileText size={14} />}
              <span>Download PDF</span>
            </button>
            <button
              type="button"
              onClick={() => void handleExport('xlsx')}
              disabled={loading || exportingFormat !== null}
              style={ui.btnSecondary}
            >
              {exportingFormat === 'xlsx' ? <Loader2 size={14} className="animate-spin" /> : <FileSpreadsheet size={14} />}
              <span>Excel</span>
            </button>
            <button
              type="button"
              onClick={() => void handleExport('csv')}
              disabled={loading || exportingFormat !== null}
              style={ui.btnSecondary}
            >
              {exportingFormat === 'csv' ? <Loader2 size={14} className="animate-spin" /> : <Download size={14} />}
              <span>CSV</span>
            </button>
          </div>
        </div>

        {rangePreset === 'custom' && (
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <span style={{ fontSize: fonts.size.xs, fontWeight: 700, color: tokens.textMuted }}>CUSTOM DATES:</span>
            <input
              type="date"
              aria-label="Start date"
              value={startDate}
              onChange={(e) => {
                setStartDate(e.target.value);
                setCurrentPage(1);
              }}
              style={{ ...ui.input, width: 155, padding: '6px 8px', fontSize: fonts.size.sm }}
            />
            <span style={{ fontSize: fonts.size.xs, color: tokens.textMuted, fontWeight: 700 }}>to</span>
            <input
              type="date"
              aria-label="End date"
              value={endDate}
              onChange={(e) => {
                setEndDate(e.target.value);
                setCurrentPage(1);
              }}
              style={{ ...ui.input, width: 155, padding: '6px 8px', fontSize: fonts.size.sm }}
            />
          </div>
        )}
      </div>

      {/* Summary Cards */}
      <div
        className="no-print"
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 175px), 1fr))',
          gap: 10,
        }}
      >
        <StatsCard
          label="FIRST RECORDED DATE"
          value={summary?.first_recorded_display || '—'}
          helpText="Start of your attendance log"
          badge={<Calendar size={17} color={brand.primary} />}
        />
        <StatsCard
          label="TOTAL DAYS LOGGED"
          value={(summary?.total_days_logged ?? 0).toLocaleString()}
          helpText={data?.filters?.date_range_label || 'All Time'}
          badge={<Clock size={17} color={brand.secondary} />}
        />
        <StatsCard
          label="PRESENT (ON TIME)"
          value={(summary?.present_count ?? 0).toLocaleString()}
          valueColor={brand.success}
          helpText="Verified on-time check-ins"
          badge={<CheckCircle2 size={17} color={brand.success} />}
        />
        <StatsCard
          label="LATE"
          value={(summary?.late_count ?? 0).toLocaleString()}
          valueColor={brand.warning}
          helpText={`Early Out: ${summary?.early_out_count ?? 0}`}
          badge={<Clock size={17} color={brand.warning} />}
        />
        <StatsCard
          label="ABSENT"
          value={(summary?.absent_count ?? 0).toLocaleString()}
          valueColor={brand.danger}
          helpText={`On Leave / Pass: ${summary?.on_leave_count ?? 0}`}
          badge={<XCircle size={17} color={brand.danger} />}
        />
        <StatsCard
          label="ATTENDANCE RATE"
          value={`${summary?.attendance_rate ?? 0}%`}
          valueColor={brand.primary}
          helpText="Across logged school days"
          badge={<Percent size={17} color={brand.primary} />}
        />
      </div>

      {/* Official Print + Table Container */}
      <div className="official-print-sheet" style={{ ...ui.card, padding: 0, overflow: 'hidden' }}>
        {/* Official Print-Only DepEd Header */}
        <div className="print-only" style={{ padding: '10px 14px 12px', borderBottomWidth: 2, borderBottomStyle: 'solid', borderBottomColor: brand.primary }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
            <div style={{ width: 56, height: 56 }}>
              {schoolLogo && <img src={schoolLogo} alt="School Logo" style={{ maxWidth: '100%', maxHeight: '100%', objectFit: 'contain' }} />}
            </div>
            <div style={{ textAlign: 'center', flex: 1 }}>
              <div style={{ fontSize: '0.78rem', fontWeight: 700 }}>Republic of the Philippines • Department of Education</div>
              <div style={{ fontSize: '1.0rem', fontWeight: 900 }}>{data?.school?.school_name || schoolCtx.school_name}</div>
              <div style={{ fontSize: '0.88rem', fontWeight: 800, marginTop: 2 }}>PERSONAL ATTENDANCE HISTORY REPORT</div>
              <div style={{ fontSize: '0.74rem', marginTop: 2 }}>
                {userInfo?.full_name} ({userInfo?.employee_id}) • {userInfo?.position} • {data?.filters?.date_range_label}
              </div>
            </div>
            <div style={{ width: 56 }} />
          </div>
          <div style={{ marginTop: 8, fontSize: '0.76rem', fontWeight: 700, textAlign: 'center' }}>
            First Log: {summary?.first_recorded_display} | Days Logged: {summary?.total_days_logged ?? 0} | Present: {summary?.present_count ?? 0} | Late: {summary?.late_count ?? 0} | Absent: {summary?.absent_count ?? 0} | Rate: {summary?.attendance_rate ?? 0}%
          </div>
        </div>

        {error && (
          <div
            className="no-print"
            style={{
              ...ui.subtleBox,
              margin: 14,
              backgroundColor: tokens.dangerLight,
              borderColor: brand.danger,
              color: brand.danger,
              display: 'flex',
              alignItems: 'center',
              gap: 8,
              fontWeight: 700,
            }}
          >
            <AlertCircle size={16} />
            <span>{error}</span>
          </div>
        )}

        {loading ? (
          <div style={{ padding: 48, textAlign: 'center', color: tokens.textMuted }}>
            <Loader2 size={26} className="animate-spin" color={brand.primary} style={{ margin: '0 auto 8px', display: 'block' }} />
            <span>Loading your personal attendance history...</span>
          </div>
        ) : !data || data.records.length === 0 ? (
          <div style={{ padding: 48, textAlign: 'center', color: tokens.textMuted }}>
            <Calendar size={34} style={{ margin: '0 auto 8px', display: 'block' }} />
            <div style={{ fontWeight: 800, color: tokens.textPrimary }}>No Attendance Records Found</div>
            <div style={{ fontSize: fonts.size.sm, marginTop: 3 }}>
              {data?.message || 'No check-in records match your selected date range or status filter.'}
            </div>
          </div>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', minWidth: 780, borderCollapse: 'collapse', textAlign: 'left' }}>
              <thead>
                <tr>
                  <th style={ui.th}>Date</th>
                  <th style={ui.th}>Day of Week</th>
                  <th style={ui.th}>School Year</th>
                  <th style={ui.th}>Time In</th>
                  <th style={ui.th}>Time Out</th>
                  <th style={ui.th}>Verification Method</th>
                  <th style={ui.th}>Status</th>
                  <th style={ui.th}>Remarks</th>
                </tr>
              </thead>
              <tbody>
                {data.records.map((row) => (
                  <tr key={row.id}>
                    <td style={{ ...ui.td, fontWeight: 800 }}>{row.date_display}</td>
                    <td style={ui.td}>{row.day_of_week}</td>
                    <td style={{ ...ui.td, fontSize: fonts.size.sm }}>{row.school_year}</td>
                    <td style={{ ...ui.td, fontFamily: fonts.mono, fontWeight: 700 }}>{row.time_in}</td>
                    <td style={{ ...ui.td, fontFamily: fonts.mono, fontWeight: 700 }}>{row.time_out}</td>
                    <td style={{ ...ui.td, fontSize: fonts.size.sm }}>{row.verification_method}</td>
                    <td style={ui.td}>
                      <StatusBadge
                        status={row.status === 'EARLY_OUT' ? 'LATE' : row.status === 'ON_LEAVE' ? 'ON_OFFICIAL_PASS' : row.status}
                        label={row.status_label}
                      />
                    </td>
                    <td style={{ ...ui.td, fontSize: fonts.size.sm, color: tokens.textSecondary }}>{row.remarks}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="no-print">
          <Pagination
            currentPage={currentPage}
            totalPages={data?.total_pages || 1}
            totalCount={data?.count || 0}
            pageSize={pageSize}
            onPageChange={setCurrentPage}
            onPageSizeChange={(next) => {
              setPageSize(next);
              setCurrentPage(1);
            }}
            itemLabel="attendance records"
          />
        </div>
      </div>
    </div>
  );
};

export default MyAttendanceHistoryPage;
