// AttendSure Web - Official DepEd Printable Sheet Building Blocks
// File: D:\AttendSure_V3\web\src\components\modals\printable\PrintableSheetParts.tsx

import React from 'react';
import { useTheme } from '../../../context/ThemeContext';
import { isSafeImageUrl, QR_COLORS } from '../../../theme/tokens';
import type {
  ClassListBlock,
  SchoolMeta,
  TeacherScheduleBlock,
} from './printableShared';

interface DepEdSheetHeaderProps {
  school?: SchoolMeta;
  docTitle: string;
  subtitle: string;
}

export const DepEdSheetHeader: React.FC<DepEdSheetHeaderProps> = ({
  school,
  docTitle,
  subtitle,
}) => {
  const { brand } = useTheme();
  const meta = school || {};
  const leftLogo = isSafeImageUrl(meta.left_logo) ? meta.left_logo : null;
  const rightLogo = isSafeImageUrl(meta.right_logo || meta.school_logo)
    ? meta.right_logo || meta.school_logo
    : null;

  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: 12,
        borderBottomWidth: 2,
        borderBottomStyle: 'solid',
        borderBottomColor: brand.primary,
        paddingBottom: 10,
        marginBottom: 12,
      }}
    >
      <div
        style={{
          width: 96,
          height: 54,
          flexShrink: 0,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'flex-start',
        }}
      >
        {leftLogo && (
          <img
            src={leftLogo}
            alt="Department Seal"
            style={{
              maxWidth: '100%',
              maxHeight: '100%',
              width: 'auto',
              height: 'auto',
              display: 'block',
              objectFit: 'contain',
            }}
          />
        )}
      </div>
      <div style={{ flex: 1, textAlign: 'center' }}>
        <div
          style={{
            fontSize: '0.68rem',
            textTransform: 'uppercase',
            letterSpacing: 0.4,
            color: QR_COLORS.foreground,
          }}
        >
          Republic of the Philippines &bull; Department of Education
        </div>
        <div style={{ fontSize: '1.05rem', fontWeight: 900, color: QR_COLORS.foreground, marginTop: 2 }}>
          {meta.school_name || 'AttendSure School'}
        </div>
        <div style={{ fontSize: '0.70rem', color: QR_COLORS.foreground, marginTop: 2 }}>
          School ID: <strong>{meta.school_id || '—'}</strong> &bull; Region:{' '}
          <strong>{meta.region || '—'}</strong> &bull; Division: <strong>{meta.division || '—'}</strong> &bull;
          SY: <strong>{meta.school_year || '—'}</strong>
        </div>
        <div
          style={{
            fontSize: '0.92rem',
            fontWeight: 800,
            color: brand.primary,
            marginTop: 6,
            textTransform: 'uppercase',
          }}
        >
          {docTitle}
        </div>
        <div style={{ fontSize: '0.74rem', fontWeight: 600, color: QR_COLORS.foreground, marginTop: 2 }}>
          {subtitle}
        </div>
      </div>
      <div
        style={{
          width: 96,
          height: 54,
          flexShrink: 0,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'flex-end',
        }}
      >
        {rightLogo && (
          <img
            src={rightLogo}
            alt="School Logo"
            style={{
              maxWidth: '100%',
              maxHeight: '100%',
              width: 'auto',
              height: 'auto',
              display: 'block',
              objectFit: 'contain',
            }}
          />
        )}
      </div>
    </div>
  );
};

interface SheetSignaturesProps {
  school?: SchoolMeta;
  preparedLabel: string;
  preparedName: string;
}

export const SheetSignatures: React.FC<SheetSignaturesProps> = ({
  school,
  preparedLabel,
  preparedName,
}) => {
  const meta = school || {};
  const principalName = meta.principal_name || meta.school_head || 'School Principal';
  const principalTitle = meta.principal_title || 'School Principal';

  return (
    <div
      style={{
        display: 'grid',
        gridTemplateColumns: '1fr 1fr',
        gap: 32,
        marginTop: 22,
        paddingTop: 6,
      }}
    >
      <div style={{ textAlign: 'center' }}>
        <div style={{ fontSize: '0.70rem', textAlign: 'left', marginBottom: 22, color: QR_COLORS.foreground }}>
          {preparedLabel}
        </div>
        <div
          style={{
            borderBottomWidth: 1,
            borderBottomStyle: 'solid',
            borderBottomColor: QR_COLORS.foreground,
            fontWeight: 800,
            fontSize: '0.78rem',
            paddingBottom: 2,
            color: QR_COLORS.foreground,
          }}
        >
          {preparedName}
        </div>
        <div style={{ fontSize: '0.68rem', marginTop: 3, color: QR_COLORS.foreground }}>
          Signature over Printed Name
        </div>
      </div>
      <div style={{ textAlign: 'center' }}>
        <div style={{ fontSize: '0.70rem', textAlign: 'left', marginBottom: 22, color: QR_COLORS.foreground }}>
          Approved By:
        </div>
        <div
          style={{
            borderBottomWidth: 1,
            borderBottomStyle: 'solid',
            borderBottomColor: QR_COLORS.foreground,
            fontWeight: 800,
            fontSize: '0.78rem',
            paddingBottom: 2,
            color: QR_COLORS.foreground,
          }}
        >
          {principalName}
        </div>
        <div style={{ fontSize: '0.68rem', marginTop: 3, color: QR_COLORS.foreground }}>
          {principalTitle}
        </div>
      </div>
    </div>
  );
};

interface TeacherScheduleSheetProps {
  schedule: TeacherScheduleBlock;
  school?: SchoolMeta;
  sheetPageStyle: React.CSSProperties;
  paperCellStyle: React.CSSProperties;
  paperThStyle: React.CSSProperties;
}

export const TeacherScheduleSheet: React.FC<TeacherScheduleSheetProps> = ({
  schedule,
  school,
  sheetPageStyle,
  paperCellStyle,
  paperThStyle,
}) => {
  const { tokens } = useTheme();

  return (
    <div className="print-pack-page" data-print-page="true" style={sheetPageStyle}>
      <DepEdSheetHeader
        school={school}
        docTitle="Official Teacher Class Schedule"
        subtitle={`${schedule.teacher_name} (${schedule.employee_id}) • ${schedule.position} • ${schedule.department}`}
      />
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          gap: 16,
          padding: '6px 10px',
          marginBottom: 10,
          borderWidth: 1,
          borderStyle: 'solid',
          borderColor: tokens.borderStrong,
          borderRadius: 4,
          fontSize: '0.74rem',
          color: QR_COLORS.foreground,
        }}
      >
        <span>
          <strong>Advisory Class:</strong>{' '}
          {schedule.advisory_sections.length > 0 ? schedule.advisory_sections.join(', ') : 'None'}
        </span>
        <span>
          <strong>Weekly Teaching Hours:</strong> {schedule.total_weekly_hours.toFixed(2)} hrs
        </span>
        <span>
          <strong>Assigned Classes:</strong> {schedule.periods.length}
        </span>
      </div>
      <table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead>
          <tr>
            <th style={paperThStyle}>Period Time</th>
            <th style={paperThStyle}>Days</th>
            <th style={paperThStyle}>Subject</th>
            <th style={paperThStyle}>Grade &amp; Section</th>
            <th style={paperThStyle}>Room</th>
            <th style={{ ...paperThStyle, textAlign: 'right' }}>Weekly Hrs</th>
          </tr>
        </thead>
        <tbody>
          {schedule.periods.length === 0 ? (
            <tr>
              <td colSpan={6} style={{ ...paperCellStyle, textAlign: 'center', fontStyle: 'italic' }}>
                No active class periods assigned.
              </td>
            </tr>
          ) : (
            schedule.periods.map((p) => (
              <tr key={p.id}>
                <td style={paperCellStyle}>{p.time_range}</td>
                <td style={paperCellStyle}>{p.day_label}</td>
                <td style={paperCellStyle}>
                  <strong>{p.subject_code}</strong> — {p.subject_title}
                </td>
                <td style={paperCellStyle}>{p.section_label}</td>
                <td style={paperCellStyle}>{p.room_name}</td>
                <td style={{ ...paperCellStyle, textAlign: 'right' }}>{p.weekly_hours.toFixed(2)}</td>
              </tr>
            ))
          )}
        </tbody>
      </table>
      <SheetSignatures school={school} preparedLabel="Prepared By:" preparedName={schedule.teacher_name} />
    </div>
  );
};

interface ClassListSheetProps {
  classList: ClassListBlock;
  school?: SchoolMeta;
  sheetPageStyle: React.CSSProperties;
  paperCellStyle: React.CSSProperties;
  paperThStyle: React.CSSProperties;
}

export const ClassListSheet: React.FC<ClassListSheetProps> = ({
  classList,
  school,
  sheetPageStyle,
  paperCellStyle,
  paperThStyle,
}) => {
  const { tokens, fonts } = useTheme();

  return (
    <div className="print-pack-page" data-print-page="true" style={sheetPageStyle}>
      <DepEdSheetHeader
        school={school}
        docTitle="Official Section Class List"
        subtitle={`${classList.section_label} • Room: ${classList.room_name} • Class Adviser: ${classList.adviser_name}`}
      />
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          gap: 16,
          padding: '6px 10px',
          marginBottom: 10,
          borderWidth: 1,
          borderStyle: 'solid',
          borderColor: tokens.borderStrong,
          borderRadius: 4,
          fontSize: '0.74rem',
          color: QR_COLORS.foreground,
        }}
      >
        <span>
          <strong>Male:</strong> {classList.male_count}
        </span>
        <span>
          <strong>Female:</strong> {classList.female_count}
        </span>
        <span>
          <strong>Combined Total:</strong> {classList.total_count}
        </span>
        <span>
          <strong>School Year:</strong> {classList.school_year || school?.school_year || '—'}
        </span>
      </div>
      <table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead>
          <tr>
            <th style={{ ...paperThStyle, width: 32, textAlign: 'right' }}>#</th>
            <th style={paperThStyle}>12-Digit LRN</th>
            <th style={paperThStyle}>Student Name</th>
            <th style={paperThStyle}>Sex</th>
            <th style={paperThStyle}>Birth Date</th>
            <th style={paperThStyle}>Guardian &amp; Contact</th>
            <th style={paperThStyle}>QR Status</th>
            <th style={paperThStyle}>Today</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td colSpan={8} style={{ ...paperThStyle, textTransform: 'none' }}>
              Male Students ({classList.male_count})
            </td>
          </tr>
          {classList.males.map((st) => (
            <tr key={`m-${st.student_id}`}>
              <td style={{ ...paperCellStyle, textAlign: 'right' }}>{st.row_number}</td>
              <td style={{ ...paperCellStyle, fontFamily: fonts.mono }}>{st.lrn}</td>
              <td style={{ ...paperCellStyle, fontWeight: 700 }}>{st.full_name}</td>
              <td style={paperCellStyle}>{st.sex}</td>
              <td style={paperCellStyle}>{st.birth_date || '—'}</td>
              <td style={paperCellStyle}>
                {[st.guardian_name, st.guardian_contact].filter(Boolean).join(' / ') || '—'}
              </td>
              <td style={paperCellStyle}>{st.qr_status}</td>
              <td style={paperCellStyle}>{st.today_status}</td>
            </tr>
          ))}
          <tr>
            <td colSpan={8} style={{ ...paperThStyle, textTransform: 'none' }}>
              Female Students ({classList.female_count})
            </td>
          </tr>
          {classList.females.map((st) => (
            <tr key={`f-${st.student_id}`}>
              <td style={{ ...paperCellStyle, textAlign: 'right' }}>{st.row_number}</td>
              <td style={{ ...paperCellStyle, fontFamily: fonts.mono }}>{st.lrn}</td>
              <td style={{ ...paperCellStyle, fontWeight: 700 }}>{st.full_name}</td>
              <td style={paperCellStyle}>{st.sex}</td>
              <td style={paperCellStyle}>{st.birth_date || '—'}</td>
              <td style={paperCellStyle}>
                {[st.guardian_name, st.guardian_contact].filter(Boolean).join(' / ') || '—'}
              </td>
              <td style={paperCellStyle}>{st.qr_status}</td>
              <td style={paperCellStyle}>{st.today_status}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <SheetSignatures school={school} preparedLabel="Class Adviser:" preparedName={classList.adviser_name} />
    </div>
  );
};
