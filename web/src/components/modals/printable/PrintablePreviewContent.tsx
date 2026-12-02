// AttendSure Web - Printable Pack Paper Preview Renderer
// File: D:\AttendSure_V3\web\src\components\modals\printable\PrintablePreviewContent.tsx

import React from 'react';
import { ShieldCheck } from 'lucide-react';
import { useTheme } from '../../../context/ThemeContext';
import { QR_COLORS } from '../../../theme/tokens';
import { QrCodeSvg } from '../../common/QrCodeSvg';
import type { PageSetupConfig } from '../../../types/pageSetup';
import type { PrintPackPayload, QrCardItem } from './printableShared';
import {
  ClassListSheet,
  DepEdSheetHeader,
  SheetSignatures,
  TeacherScheduleSheet,
} from './PrintableSheetParts';

interface PrintablePreviewContentProps {
  payload: PrintPackPayload | null;
  pageConfig: PageSetupConfig;
  sheetPageStyle: React.CSSProperties;
}

export const PrintablePreviewContent: React.FC<PrintablePreviewContentProps> = ({
  payload,
  pageConfig,
  sheetPageStyle,
}) => {
  const { tokens, brand, fonts } = useTheme();

  if (!payload) return null;

  const paperCellStyle: React.CSSProperties = {
    borderWidth: 1,
    borderStyle: 'solid',
    borderColor: tokens.borderStrong,
    padding: '5px 7px',
    fontSize: '0.74rem',
    color: QR_COLORS.foreground,
    verticalAlign: 'top',
  };

  const paperThStyle: React.CSSProperties = {
    ...paperCellStyle,
    backgroundColor: tokens.primaryLight,
    fontWeight: 800,
    fontSize: '0.70rem',
    textTransform: 'uppercase',
  };

  if (payload.pack_type === 'CLASS_SCHEDULE') {
    const blocks = payload.teacher_schedules || [];
    if (blocks.length === 0) {
      return <div style={{ textAlign: 'center', padding: 28 }}>No active class schedules matched your filter.</div>;
    }
    return (
      <>
        {blocks.map((ts) => (
          <TeacherScheduleSheet
            key={`ts-${ts.teacher_id}`}
            schedule={ts}
            school={payload.school}
            sheetPageStyle={sheetPageStyle}
            paperCellStyle={paperCellStyle}
            paperThStyle={paperThStyle}
          />
        ))}
      </>
    );
  }

  if (payload.pack_type === 'CLASS_LIST') {
    const lists = payload.class_lists || [];
    if (lists.length === 0) {
      return <div style={{ textAlign: 'center', padding: 28 }}>No enrolled students matched your filter.</div>;
    }
    return (
      <>
        {lists.map((cl) => (
          <ClassListSheet
            key={`cl-${cl.section_id}`}
            classList={cl}
            school={payload.school}
            sheetPageStyle={sheetPageStyle}
            paperCellStyle={paperCellStyle}
            paperThStyle={paperThStyle}
          />
        ))}
      </>
    );
  }

  if (payload.pack_type === 'QR_ID_CARDS') {
    const cards = payload.cards || [];
    if (cards.length === 0) {
      return (
        <div className="print-pack-page" data-print-page="true" style={sheetPageStyle}>
          <DepEdSheetHeader
            school={payload.school}
            docTitle="Printable Student QR ID Cards"
            subtitle="Total Cards: 0 • Cut along dashed lines • Signed classroom camera QR codes"
          />
          <div style={{ textAlign: 'center', padding: 28 }}>No students matched your filter for QR ID cards.</div>
        </div>
      );
    }

    const perPage =
      pageConfig.layoutMode === 'pageless' ? cards.length : pageConfig.orientation === 'landscape' ? 8 : 6;
    const chunks: QrCardItem[][] = [];
    for (let i = 0; i < cards.length; i += perPage) {
      chunks.push(cards.slice(i, i + perPage));
    }

    return (
      <>
        {chunks.map((chunk, chunkIdx) => (
          <div key={`qr-page-${chunkIdx}`} className="print-pack-page" data-print-page="true" style={sheetPageStyle}>
            <DepEdSheetHeader
              school={payload.school}
              docTitle="Printable Student QR ID Cards"
              subtitle={`Total Cards: ${cards.length} • Page ${chunkIdx + 1} of ${chunks.length} • Cut along dashed lines`}
            />
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 12 }}>
              {chunk.map((card) => (
                <div
                  key={card.student_id}
                  className="qr-card-item"
                  style={{
                    borderWidth: 1.5,
                    borderStyle: 'dashed',
                    borderColor: tokens.borderStrong,
                    borderRadius: 10,
                    overflow: 'hidden',
                    backgroundColor: QR_COLORS.background,
                  }}
                >
                  <div
                    style={{
                      backgroundColor: brand.buttonBg,
                      color: tokens.onPrimary,
                      padding: '8px 10px',
                      textAlign: 'center',
                    }}
                  >
                    <div
                      style={{
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: 4,
                        fontSize: '0.68rem',
                        fontWeight: 800,
                      }}
                    >
                      <ShieldCheck size={12} />
                      <span>OFFICIAL STUDENT QR ID</span>
                    </div>
                    <div style={{ fontSize: '0.64rem', opacity: 0.92, marginTop: 1 }}>{card.school_name}</div>
                  </div>

                  <div
                    style={{
                      padding: '10px 12px',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      gap: 10,
                    }}
                  >
                    <div style={{ textAlign: 'left', flex: 1, minWidth: 0 }}>
                      <div style={{ fontWeight: 800, fontSize: '0.84rem', color: QR_COLORS.foreground }}>
                        {card.full_name}
                      </div>
                      <div style={{ fontSize: '0.72rem', color: QR_COLORS.foreground, marginTop: 2 }}>
                        {card.grade_section}
                      </div>
                      <div
                        style={{
                          fontFamily: fonts.mono,
                          fontSize: '0.74rem',
                          fontWeight: 800,
                          color: brand.primary,
                          marginTop: 5,
                        }}
                      >
                        LRN: {card.lrn}
                      </div>
                      <div style={{ fontSize: '0.66rem', color: QR_COLORS.foreground, marginTop: 4 }}>
                        Adviser: {card.adviser_name}
                      </div>
                      <div style={{ fontSize: '0.64rem', color: QR_COLORS.foreground, marginTop: 1 }}>
                        SY {card.school_year || payload.school?.school_year || '—'}
                      </div>
                    </div>

                    <div
                      style={{
                        padding: 4,
                        borderWidth: 1,
                        borderStyle: 'solid',
                        borderColor: tokens.borderStrong,
                        borderRadius: 6,
                        backgroundColor: QR_COLORS.background,
                        flexShrink: 0,
                      }}
                    >
                      <QrCodeSvg value={card.qr_payload} size={92} label={`QR code for ${card.full_name}`} />
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        ))}
      </>
    );
  }

  if (payload.pack_type === 'TEACHER_DIRECTORY') {
    const teachers = payload.teachers || [];
    return (
      <div className="print-pack-page" data-print-page="true" style={sheetPageStyle}>
        <DepEdSheetHeader
          school={payload.school}
          docTitle="School Teachers Directory"
          subtitle={`Total Teachers: ${teachers.length} • Generated: ${payload.generated_at}`}
        />
        <table style={{ width: '100%', borderCollapse: 'collapse' }}>
          <thead>
            <tr>
              <th style={paperThStyle}>Employee ID</th>
              <th style={paperThStyle}>Full Name</th>
              <th style={paperThStyle}>Position</th>
              <th style={paperThStyle}>Department</th>
              <th style={paperThStyle}>Status</th>
              <th style={paperThStyle}>Advisory Class</th>
              <th style={{ ...paperThStyle, textAlign: 'right' }}>Classes</th>
              <th style={paperThStyle}>Contact</th>
              <th style={paperThStyle}>Phone Binding</th>
            </tr>
          </thead>
          <tbody>
            {teachers.length === 0 ? (
              <tr>
                <td colSpan={9} style={{ ...paperCellStyle, textAlign: 'center', fontStyle: 'italic' }}>
                  No teachers matched your filter.
                </td>
              </tr>
            ) : (
              teachers.map((t) => (
                <tr key={t.teacher_id}>
                  <td style={{ ...paperCellStyle, fontFamily: fonts.mono }}>{t.employee_id}</td>
                  <td style={{ ...paperCellStyle, fontWeight: 700 }}>{t.full_name}</td>
                  <td style={paperCellStyle}>{t.position}</td>
                  <td style={paperCellStyle}>{t.department}</td>
                  <td style={paperCellStyle}>{t.teaching_status}</td>
                  <td style={paperCellStyle}>{t.advisory_label}</td>
                  <td style={{ ...paperCellStyle, textAlign: 'right' }}>
                    {t.scheduled_periods_count} ({t.weekly_hours.toFixed(1)}h)
                  </td>
                  <td style={paperCellStyle}>{t.contact_number || t.email || '—'}</td>
                  <td style={paperCellStyle}>{t.phone_status}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
        <SheetSignatures school={payload.school} preparedLabel="Prepared By:" preparedName={payload.generated_by} />
      </div>
    );
  }

  // COMPLETE_TEACHER_PACKET
  const packets = payload.packets || [];
  if (packets.length === 0) {
    return <div style={{ textAlign: 'center', padding: 28 }}>No schedules or class lists matched your filter.</div>;
  }

  const elements: React.ReactNode[] = [];
  packets.forEach((pkt) => {
    elements.push(
      <TeacherScheduleSheet
        key={`pkt-sched-${pkt.teacher_id}`}
        schedule={pkt}
        school={payload.school}
        sheetPageStyle={sheetPageStyle}
        paperCellStyle={paperCellStyle}
        paperThStyle={paperThStyle}
      />
    );
    pkt.class_lists.forEach((cl) => {
      elements.push(
        <ClassListSheet
          key={`pkt-${pkt.teacher_id}-cl-${cl.section_id}`}
          classList={cl}
          school={payload.school}
          sheetPageStyle={sheetPageStyle}
          paperCellStyle={paperCellStyle}
          paperThStyle={paperThStyle}
        />
      );
    });
  });

  return <>{elements}</>;
};
