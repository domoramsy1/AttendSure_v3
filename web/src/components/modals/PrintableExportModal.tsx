// AttendSure Web - Printable Export Modal
// File: D:\AttendSure_V3\web\src\components\modals\PrintableExportModal.tsx

/**
 * AttendSure - Printable & Downloadable Schedules, Class Lists, QR ID Cards & Directory Modal
 * File: web/src/components/modals/PrintableExportModal.tsx
 *
 * Supports Print, PDF (.pdf), Excel (.xls), Word (.doc), and CSV (.csv) exports
 * with All vs Selected Only filtering, DepEd headers/signatures, and AuditLog recording.
 */

import React, { useState, useEffect, useRef, useCallback, useMemo } from 'react';
import { Loader2, AlertCircle } from 'lucide-react';
import apiClient from '../../api/client';
import { API_ROUTES, extractApiError } from '../../api/routes';
import { useTheme } from '../../context/ThemeContext';
import { useAlert } from '../../context/AlertContext';
import { QR_COLORS } from '../../theme/tokens';
import { Modal } from '../ui/Modal';
import { PageSetupModal } from '../common/PageSetupModal';
import { PAPER_SIZES, type PageSetupConfig } from '../../types/pageSetup';
import {
  buildAuditStamp,
  logOfficialReportAudit,
  exportElementToLocalPdf,
  exportElementToExcel,
  exportElementToWord,
  printHtmlWithPageSetup,
  triggerBlobDownload,
} from '../../utils/reportExporters';
import {
  DEFAULT_PRINT_PACK_PAGE_SETUP,
  EMPTY_IDS,
  EMPTY_OPTIONS,
  PACK_LABELS,
  type PrintPackPayload,
  type PrintPackScope,
  type PrintPackType,
  type PrintableExportModalProps,
  type SelectableOption,
} from './printable/printableShared';
import { PrintableControlsBar } from './printable/PrintableControlsBar';
import { PrintablePreviewContent } from './printable/PrintablePreviewContent';

export type {
  PrintPackType,
  PrintPackScope,
  SelectableOption,
  PrintableExportModalProps,
};

export const PrintableExportModal: React.FC<PrintableExportModalProps> = ({
  isOpen,
  onClose,
  title = 'Download & Print Official Sheets',
  defaultPackType,
  allowedPackTypes,
  initialScope = 'ALL',
  preselectedSectionIds = EMPTY_IDS,
  preselectedPeriodIds = EMPTY_IDS,
  preselectedTeacherIds = EMPTY_IDS,
  preselectedStudentIds = EMPTY_IDS,
  sectionOptions = EMPTY_OPTIONS,
  teacherOptions = EMPTY_OPTIONS,
  isSchoolLeader = false,
}) => {
  const { tokens, brand, fonts, radius, ui } = useTheme();
  const { showAlert } = useAlert();

  const [packType, setPackType] = useState<PrintPackType>(defaultPackType);
  const [scope, setScope] = useState<PrintPackScope>(initialScope);
  const [pickedSectionIds, setPickedSectionIds] = useState<number[]>(() => [...preselectedSectionIds]);
  const [pickedTeacherIds, setPickedTeacherIds] = useState<number[]>(() => [...preselectedTeacherIds]);
  const [pickedPeriodIds, setPickedPeriodIds] = useState<number[]>(() => [...preselectedPeriodIds]);
  const [pickedStudentIds, setPickedStudentIds] = useState<number[]>(() => [...preselectedStudentIds]);
  const [syncedOpen, setSyncedOpen] = useState<boolean>(false);
  const [refreshTick, setRefreshTick] = useState<number>(0);

  const [payload, setPayload] = useState<PrintPackPayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [exporting, setExporting] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pageConfig, setPageConfig] = useState<PageSetupConfig>(DEFAULT_PRINT_PACK_PAGE_SETUP);
  const [isPageSetupOpen, setIsPageSetupOpen] = useState(false);

  const paperDims = useMemo(() => {
    const p = PAPER_SIZES[pageConfig.paperSize] || PAPER_SIZES.a4;
    return pageConfig.orientation === 'landscape'
      ? { widthIn: p.height, heightIn: p.width }
      : { widthIn: p.width, heightIn: p.height };
  }, [pageConfig.paperSize, pageConfig.orientation]);

  const sheetPageStyle = useMemo<React.CSSProperties>(
    () => ({
      width: '100%',
      maxWidth: `${paperDims.widthIn}in`,
      margin: '0 auto 18px',
      paddingTop: `${pageConfig.margins.top}in`,
      paddingRight: `${pageConfig.margins.right}in`,
      paddingBottom: `${pageConfig.margins.bottom}in`,
      paddingLeft: `${pageConfig.margins.left}in`,
      backgroundColor: pageConfig.pageColor || QR_COLORS.background,
      color: QR_COLORS.foreground,
      boxSizing: 'border-box',
      borderWidth: 1,
      borderStyle: 'solid',
      borderColor: tokens.borderSubtle,
      borderRadius: 6,
    }),
    [paperDims.widthIn, pageConfig.margins, pageConfig.pageColor, tokens.borderSubtle]
  );

  const sheetRef = useRef<HTMLDivElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const wasOpenRef = useRef<boolean>(false);

  // Sync incoming selection props ONLY when transitioning from closed -> open
  // (Prevents infinite re-fetch loops and avoids firing a stale preview request before props sync)
  useEffect(() => {
    if (isOpen && !wasOpenRef.current) {
      setPackType(defaultPackType);
      setScope(initialScope);
      setPickedSectionIds([...preselectedSectionIds]);
      setPickedTeacherIds([...preselectedTeacherIds]);
      setPickedPeriodIds([...preselectedPeriodIds]);
      setPickedStudentIds([...preselectedStudentIds]);
      setError(null);
      setSyncedOpen(true);
    } else if (!isOpen && wasOpenRef.current) {
      abortRef.current?.abort();
      setSyncedOpen(false);
    }
    wasOpenRef.current = isOpen;
  }, [
    isOpen,
    defaultPackType,
    initialScope,
    preselectedSectionIds,
    preselectedTeacherIds,
    preselectedPeriodIds,
    preselectedStudentIds,
  ]);

  const hasAnySelection = useMemo(() => {
    if (packType === 'TEACHER_DIRECTORY') {
      return pickedTeacherIds.length > 0;
    }
    return (
      pickedSectionIds.length > 0 ||
      pickedTeacherIds.length > 0 ||
      pickedPeriodIds.length > 0 ||
      pickedStudentIds.length > 0
    );
  }, [packType, pickedSectionIds, pickedTeacherIds, pickedPeriodIds, pickedStudentIds]);

  const buildRequestBody = useCallback(
    (exportFormat: 'json' | 'html' | 'csv', actionMode: 'PRINT' | 'EXPORT' = 'EXPORT') => {
      const body: Record<string, unknown> = {
        pack_type: packType,
        scope,
        export_format: exportFormat,
        action_mode: actionMode,
      };
      if (scope === 'SELECTED') {
        if (pickedSectionIds.length > 0 && packType !== 'TEACHER_DIRECTORY') {
          body.section_ids = pickedSectionIds;
        }
        if (pickedTeacherIds.length > 0 && isSchoolLeader) {
          body.teacher_ids = pickedTeacherIds;
        }
        if (
          pickedPeriodIds.length > 0 &&
          (packType === 'CLASS_SCHEDULE' || packType === 'COMPLETE_TEACHER_PACKET')
        ) {
          body.period_ids = pickedPeriodIds;
        }
        if (
          pickedStudentIds.length > 0 &&
          (packType === 'CLASS_LIST' ||
            packType === 'QR_ID_CARDS' ||
            packType === 'COMPLETE_TEACHER_PACKET')
        ) {
          body.student_ids = pickedStudentIds;
        }
      }
      return body;
    },
    [
      packType,
      scope,
      pickedSectionIds,
      pickedTeacherIds,
      pickedPeriodIds,
      pickedStudentIds,
      isSchoolLeader,
    ]
  );

  // Primitive serialized key guarantees preview fetches ONLY when query parameters genuinely change
  const previewRequestKey = useMemo(
    () => JSON.stringify(buildRequestBody('json', 'EXPORT')),
    [buildRequestBody]
  );

  useEffect(() => {
    if (!isOpen || !syncedOpen) return;
    if (scope === 'SELECTED' && !hasAnySelection) {
      abortRef.current?.abort();
      setPayload(null);
      setError(null);
      setLoading(false);
      return;
    }

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    let cancelled = false;
    setLoading(true);
    setError(null);

    const requestBody = JSON.parse(previewRequestKey) as Record<string, unknown>;
    apiClient
      .post<PrintPackPayload>(API_ROUTES.reports.printPack, requestBody, {
        signal: controller.signal,
      })
      .then((res) => {
        if (!cancelled) {
          setPayload(res.data);
        }
      })
      .catch((err: unknown) => {
        const maybeCancel = err as { code?: string; name?: string };
        if (
          cancelled ||
          maybeCancel?.code === 'ERR_CANCELED' ||
          maybeCancel?.name === 'CanceledError'
        ) {
          return;
        }
        setPayload(null);
        setError(extractApiError(err, 'Could not load the printable sheet right now.'));
      })
      .finally(() => {
        if (!cancelled && abortRef.current === controller) {
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [isOpen, syncedOpen, scope, hasAnySelection, previewRequestKey, refreshTick]);

  const handleRefreshPreview = () => {
    setRefreshTick((prev) => prev + 1);
  };

  const toggleId = (
    list: number[],
    id: number,
    setter: React.Dispatch<React.SetStateAction<number[]>>
  ) => {
    setter(list.includes(id) ? list.filter((item) => item !== id) : [...list, id]);
  };

  const baseFilename = useMemo(() => {
    const stamp = new Date().toISOString().slice(0, 10);
    return `AttendSure_${packType.toLowerCase()}_${scope.toLowerCase()}_${stamp}`;
  }, [packType, scope]);

  const handlePrint = async () => {
    if (!sheetRef.current || !payload) return;
    setExporting('PRINT');
    try {
      const audit = buildAuditStamp(packType, payload.school?.school_id);
      printHtmlWithPageSetup({
        title: PACK_LABELS[packType],
        bodyHtml: sheetRef.current.innerHTML,
        pageConfig,
        auditFooter: audit,
        extraCss: `
          body { font-size: 11px; }
          th, td { border: 1px solid ${tokens.borderStrong}; padding: 5px 6px; text-align: left; }
        `,
      });

      void logOfficialReportAudit({
        reportName: PACK_LABELS[packType],
        trackingId: audit.trackingId,
        printedAt: audit.printedAt,
        action: 'PRINT',
      });
    } catch (err) {
      showAlert({
        title: 'Print Failed',
        message: extractApiError(err, 'Could not open the print dialog.'),
        type: 'error',
      });
    } finally {
      setExporting(null);
    }
  };

  const handleExportPdf = async () => {
    if (!sheetRef.current || !payload) return;
    setExporting('PDF');
    try {
      const audit = buildAuditStamp(packType, payload.school?.school_id);
      await exportElementToLocalPdf({
        element: sheetRef.current,
        filename: baseFilename,
        pageWidthInches: paperDims.widthIn,
        pageHeightInches: paperDims.heightIn,
        orientation: pageConfig.orientation,
        pageColor: pageConfig.pageColor || QR_COLORS.background,
        pageless: pageConfig.layoutMode === 'pageless',
        marginsInches: [0, 0, 0, 0],
      });
      void logOfficialReportAudit({
        reportName: PACK_LABELS[packType],
        trackingId: audit.trackingId,
        printedAt: audit.printedAt,
        action: 'PDF',
      });
      showAlert({
        title: 'PDF Saved',
        message: `${PACK_LABELS[packType]} was saved as a PDF file.`,
        type: 'success',
      });
    } catch (err) {
      showAlert({
        title: 'PDF Export Failed',
        message: extractApiError(err, 'Could not generate the PDF file.'),
        type: 'error',
      });
    } finally {
      setExporting(null);
    }
  };

  const handleExportOffice = async (kind: 'EXCEL' | 'WORD') => {
    if (!sheetRef.current || !payload) return;
    setExporting(kind);
    try {
      const audit = buildAuditStamp(packType, payload.school?.school_id);
      if (kind === 'EXCEL') {
        await exportElementToExcel(sheetRef.current, baseFilename, audit);
      } else {
        await exportElementToWord(sheetRef.current, baseFilename, audit);
      }
      void logOfficialReportAudit({
        reportName: PACK_LABELS[packType],
        trackingId: audit.trackingId,
        printedAt: audit.printedAt,
        action: kind,
      });
      showAlert({
        title: kind === 'EXCEL' ? 'Excel File Downloaded' : 'Word Document Downloaded',
        message: `${PACK_LABELS[packType]} is ready in your downloads folder.`,
        type: 'success',
      });
    } catch (err) {
      showAlert({
        title: 'Download Failed',
        message: extractApiError(err, 'Could not create the download file.'),
        type: 'error',
      });
    } finally {
      setExporting(null);
    }
  };

  const handleExportCsv = async () => {
    if (!payload) return;
    setExporting('CSV');
    try {
      const audit = buildAuditStamp(packType, payload.school?.school_id);
      const res = await apiClient.post(
        API_ROUTES.reports.printPack,
        buildRequestBody('csv', 'EXPORT'),
        { responseType: 'blob' }
      );
      const blob = new Blob([res.data], { type: 'text/csv;charset=utf-8;' });
      triggerBlobDownload(blob, `${baseFilename}.csv`);
      void logOfficialReportAudit({
        reportName: PACK_LABELS[packType],
        trackingId: audit.trackingId,
        printedAt: audit.printedAt,
        action: 'CSV',
      });
      showAlert({
        title: 'CSV Downloaded',
        message: `${PACK_LABELS[packType]} CSV was saved safely.`,
        type: 'success',
      });
    } catch (err) {
      showAlert({
        title: 'CSV Export Failed',
        message: extractApiError(err, 'Could not download the CSV file.'),
        type: 'error',
      });
    } finally {
      setExporting(null);
    }
  };

  const showSectionPicker =
    scope === 'SELECTED' && sectionOptions.length > 0 && packType !== 'TEACHER_DIRECTORY';
  const showTeacherPicker =
    scope === 'SELECTED' &&
    isSchoolLeader &&
    teacherOptions.length > 0 &&
    (packType === 'TEACHER_DIRECTORY' ||
      packType === 'CLASS_SCHEDULE' ||
      packType === 'COMPLETE_TEACHER_PACKET');

  const selectedSummaryText = useMemo(() => {
    const parts: string[] = [];
    if (pickedStudentIds.length > 0) parts.push(`${pickedStudentIds.length} students`);
    if (pickedPeriodIds.length > 0) parts.push(`${pickedPeriodIds.length} periods`);
    if (pickedSectionIds.length > 0) parts.push(`${pickedSectionIds.length} sections`);
    if (pickedTeacherIds.length > 0) parts.push(`${pickedTeacherIds.length} teachers`);
    return parts.join(', ');
  }, [pickedStudentIds, pickedPeriodIds, pickedSectionIds, pickedTeacherIds]);

  return (
    <Modal isOpen={isOpen} onClose={onClose} title={title} maxWidth="1060px">
      <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <PrintableControlsBar
          packType={packType}
          allowedPackTypes={allowedPackTypes}
          onSelectPackType={setPackType}
          scope={scope}
          onSelectScope={setScope}
          selectedSummaryText={selectedSummaryText}
          showSectionPicker={showSectionPicker}
          sectionOptions={sectionOptions}
          pickedSectionIds={pickedSectionIds}
          onToggleSection={(id) => toggleId(pickedSectionIds, id, setPickedSectionIds)}
          showTeacherPicker={showTeacherPicker}
          teacherOptions={teacherOptions}
          pickedTeacherIds={pickedTeacherIds}
          onToggleTeacher={(id) => toggleId(pickedTeacherIds, id, setPickedTeacherIds)}
          pageConfig={pageConfig}
          onOpenPageSetup={() => setIsPageSetupOpen(true)}
          hasPayload={Boolean(payload)}
          loading={loading}
          exporting={exporting}
          onPrint={() => void handlePrint()}
          onExportPdf={() => void handleExportPdf()}
          onExportExcel={() => void handleExportOffice('EXCEL')}
          onExportWord={() => void handleExportOffice('WORD')}
          onExportCsv={() => void handleExportCsv()}
          onRefreshPreview={handleRefreshPreview}
        />

        {/* 3. Live Paper Preview */}
        {error && (
          <div
            style={{
              ...ui.subtleBox,
              backgroundColor: tokens.dangerLight,
              borderColor: brand.danger,
              color: brand.danger,
              display: 'flex',
              alignItems: 'center',
              gap: 8,
              fontWeight: 700,
              fontSize: fonts.size.sm,
            }}
          >
            <AlertCircle size={16} />
            <span>{error}</span>
          </div>
        )}

        {scope === 'SELECTED' && !hasAnySelection ? (
          <div
            style={{
              ...ui.subtleBox,
              padding: 28,
              textAlign: 'center',
              color: tokens.textSecondary,
              fontSize: fonts.size.sm,
            }}
          >
            Check at least one item in the table or pick sections/teachers above to preview{' '}
            <strong>Selected Only</strong>, or switch to <strong>All Accessible</strong>.
          </div>
        ) : loading ? (
          <div style={{ padding: 48, textAlign: 'center', color: tokens.textMuted }}>
            <Loader2
              size={26}
              className="animate-spin"
              color={brand.primary}
              style={{ margin: '0 auto 8px', display: 'block' }}
            />
            <span style={{ fontSize: fonts.size.sm, fontWeight: 700 }}>
              Preparing printable {PACK_LABELS[packType].toLowerCase()}...
            </span>
          </div>
        ) : (
          <div
            style={{
              maxHeight: '52vh',
              overflowY: 'auto',
              borderWidth: 1,
              borderStyle: 'solid',
              borderColor: tokens.borderStrong,
              borderRadius: radius.md,
              backgroundColor: QR_COLORS.background,
              color: QR_COLORS.foreground,
              padding: 18,
            }}
          >
            <div ref={sheetRef}>
              <PrintablePreviewContent
                payload={payload}
                pageConfig={pageConfig}
                sheetPageStyle={sheetPageStyle}
              />
            </div>
          </div>
        )}
      </div>

      <PageSetupModal
        isOpen={isPageSetupOpen}
        onClose={() => setIsPageSetupOpen(false)}
        currentConfig={pageConfig}
        onLiveChange={setPageConfig}
        onApply={(cfg) => setPageConfig(cfg)}
        reportTitle={PACK_LABELS[packType]}
      />
    </Modal>
  );
};

export default PrintableExportModal;
