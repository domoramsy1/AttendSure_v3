// AttendSure Mobile - Gate Pass Detail Modal
// File: D:\AttendSure_V3\mobile\src\components\gatepass\GatePassDetailModal.tsx

import React, { useMemo } from 'react';
import {
  Modal,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { Image } from 'expo-image';
import QRCode from 'react-native-qrcode-svg';
import { useThemeMode } from '../../context/ThemeContext';
import { cleanText, QR_COLORS, type ThemePalette } from '../../constants/theme';
import { formatDateTime12h } from '../../utils/formatters';
import { resolveMediaUrl } from '../../utils/helpers';
import {
  extractFilenameFromUrl,
  formatPassStatusLabel,
  isPdfReference,
  type ExitPassItem,
} from './gatePassShared';

export interface GatePassDetailModalProps {
  selectedPass: ExitPassItem | null;
  onClose: () => void;
  serverBase: string;
  currentUserId?: number;
  isLeader: boolean;
  allowStudentPass: boolean;
  actionBusy: boolean;
  onOpenExternalDocument: (url: string | null) => void;
  onMarkReturned: (pass: ExitPassItem) => void;
  onApprove: (pass: ExitPassItem) => void;
  onEdit: (pass: ExitPassItem) => void;
  onCancel: (pass: ExitPassItem) => void;
  onDelete: (pass: ExitPassItem) => void;
}

export const GatePassDetailModal: React.FC<GatePassDetailModalProps> = ({
  selectedPass,
  onClose,
  serverBase,
  currentUserId,
  isLeader,
  allowStudentPass,
  actionBusy,
  onOpenExternalDocument,
  onMarkReturned,
  onApprove,
  onEdit,
  onCancel,
  onDelete,
}) => {
  const { palette, fonts } = useThemeMode();
  const styles = useMemo(() => createStyles(palette, fonts), [palette, fonts]);

  const selectedPassProofUrl = selectedPass
    ? resolveMediaUrl(selectedPass.attachment_url || selectedPass.attachment, serverBase)
    : null;
  const selectedPassProofIsPdf = isPdfReference(selectedPassProofUrl);

  return (
    <Modal visible={Boolean(selectedPass)} transparent animationType="slide" onRequestClose={onClose}>
      <View style={styles.modalBg}>
        <View style={styles.modalCard}>
          <View style={styles.modalHeader}>
            <Text style={styles.modalHeading}>Exit Pass Details</Text>
            <TouchableOpacity onPress={onClose}>
              <Ionicons name="close" size={22} color={palette.textPrimary} />
            </TouchableOpacity>
          </View>

          {selectedPass && (
            <ScrollView showsVerticalScrollIndicator={false}>
              <View style={styles.qrArea}>
                <View style={styles.qrQuietZone}>
                  <QRCode
                    value={`ATTENDSURE-PASS:${cleanText(selectedPass.pass_number, 64)}`}
                    size={155}
                    color={QR_COLORS.foreground}
                    backgroundColor={QR_COLORS.background}
                  />
                </View>
                <Text style={styles.qrHint}>
                  {selectedPass.pass_status === 'PENDING_APPROVAL'
                    ? 'Waiting for a school leader (Admin, Principal, or Department Head) to approve this locator slip.'
                    : selectedPass.pass_scope === 'STUDENT'
                      ? 'Student exit pass issued after verifying the parent’s hardcopy excuse letter at school.'
                      : 'Approved official locator slip protecting the teacher from false alerts until the scheduled return time.'}
                </Text>
              </View>

              <View style={styles.infoRow}>
                <Text style={styles.infoLabel}>Pass Number:</Text>
                <Text style={styles.infoVal}>{selectedPass.pass_number}</Text>
              </View>
              <View style={styles.infoRow}>
                <Text style={styles.infoLabel}>Holder:</Text>
                <Text style={styles.infoVal}>{selectedPass.person_name}</Text>
              </View>
              {selectedPass.pass_type ? (
                <View style={styles.infoRow}>
                  <Text style={styles.infoLabel}>Pass Type:</Text>
                  <Text style={styles.infoVal}>{selectedPass.pass_type}</Text>
                </View>
              ) : null}
              <View style={styles.infoRow}>
                <Text style={styles.infoLabel}>Destination:</Text>
                <Text style={styles.infoVal}>{selectedPass.destination}</Text>
              </View>
              <View style={styles.infoRow}>
                <Text style={styles.infoLabel}>Reason:</Text>
                <Text style={styles.infoVal}>{selectedPass.reason}</Text>
              </View>
              <View style={styles.infoRow}>
                <Text style={styles.infoLabel}>Valid Until:</Text>
                <Text style={styles.infoVal}>{formatDateTime12h(selectedPass.valid_until)}</Text>
              </View>
              <View style={styles.infoRow}>
                <Text style={styles.infoLabel}>Status:</Text>
                <Text style={styles.infoVal}>{formatPassStatusLabel(selectedPass.pass_status)}</Text>
              </View>
              {selectedPass.issued_by_name ? (
                <View style={styles.infoRow}>
                  <Text style={styles.infoLabel}>Issued / Requested By:</Text>
                  <Text style={styles.infoVal}>{selectedPass.issued_by_name}</Text>
                </View>
              ) : null}
              {selectedPass.approved_by_name ? (
                <View style={styles.infoRow}>
                  <Text style={styles.infoLabel}>Approved By:</Text>
                  <Text style={styles.infoVal}>{selectedPass.approved_by_name}</Text>
                </View>
              ) : null}

              {selectedPassProofUrl ? (
                <View style={styles.proofBox}>
                  <Text style={styles.infoLabel}>
                    {selectedPass.pass_scope === 'STUDENT'
                      ? 'Attached Hardcopy Excuse Letter / Proof:'
                      : 'Attached Supporting Proof Document:'}
                  </Text>
                  {selectedPassProofIsPdf ? (
                    <View style={styles.docPreviewCard}>
                      <View style={styles.docBadge}>
                        <Ionicons name="document-text-outline" size={20} color={palette.primary} />
                        <Text style={styles.docBadgeText}>PDF</Text>
                      </View>
                      <View style={{ flex: 1 }}>
                        <Text style={styles.docFileName} numberOfLines={1}>
                          {extractFilenameFromUrl(selectedPassProofUrl)}
                        </Text>
                        <Text style={styles.docMetaText}>PDF Proof Document</Text>
                      </View>
                      <TouchableOpacity
                        style={styles.openDocSmallBtn}
                        onPress={() => onOpenExternalDocument(selectedPassProofUrl)}
                      >
                        <Text style={styles.openDocSmallBtnText}>Open / View</Text>
                      </TouchableOpacity>
                    </View>
                  ) : (
                    <>
                      <Image
                        source={{ uri: selectedPassProofUrl }}
                        style={styles.proofImage}
                        contentFit="contain"
                      />
                      <TouchableOpacity
                        style={[styles.proofActionBtn, { marginTop: 4 }]}
                        onPress={() => onOpenExternalDocument(selectedPassProofUrl)}
                      >
                        <Ionicons name="open-outline" size={14} color={palette.primary} />
                        <Text style={styles.proofActionBtnText}>Open Full Image</Text>
                      </TouchableOpacity>
                    </>
                  )}
                </View>
              ) : null}

              {(selectedPass.pass_status === 'ACTIVE' || selectedPass.pass_status === 'OVERDUE') && (
                <TouchableOpacity
                  style={[styles.confirmExitBtn, actionBusy && { opacity: 0.6 }]}
                  onPress={() => onMarkReturned(selectedPass)}
                  disabled={actionBusy}
                >
                  <Ionicons name="checkmark-circle" size={16} color={palette.onPrimary} />
                  <Text style={styles.confirmExitBtnText}>Mark Returned to Campus</Text>
                </TouchableOpacity>
              )}

              {isLeader &&
                selectedPass.pass_scope === 'TEACHER' &&
                selectedPass.pass_status === 'PENDING_APPROVAL' && (
                  <TouchableOpacity
                    style={[
                      styles.confirmExitBtn,
                      { backgroundColor: palette.success, marginTop: 8 },
                      actionBusy && { opacity: 0.6 },
                    ]}
                    onPress={() => onApprove(selectedPass)}
                    disabled={actionBusy}
                  >
                    <Ionicons name="shield-checkmark-outline" size={16} color={palette.onPrimary} />
                    <Text style={styles.confirmExitBtnText}>Approve Official Locator Slip</Text>
                  </TouchableOpacity>
                )}

              {(() => {
                const isIssuer =
                  currentUserId !== undefined &&
                  selectedPass.issued_by !== undefined &&
                  selectedPass.issued_by !== null &&
                  Number(selectedPass.issued_by) === Number(currentUserId);
                const isOwnStudentPass =
                  allowStudentPass && selectedPass.pass_scope === 'STUDENT' && isIssuer;
                const isOwnPendingTeacherSlip =
                  selectedPass.pass_scope === 'TEACHER' &&
                  selectedPass.pass_status === 'PENDING_APPROVAL' &&
                  isIssuer;
                const canEditOrDelete =
                  isLeader ||
                  isOwnPendingTeacherSlip ||
                  (isOwnStudentPass && selectedPass.pass_status !== 'RETURNED');
                const canCancelSelected =
                  (selectedPass.pass_status === 'PENDING_APPROVAL' ||
                    selectedPass.pass_status === 'ACTIVE' ||
                    selectedPass.pass_status === 'OVERDUE') &&
                  (isLeader || isOwnStudentPass);
                if (!canEditOrDelete && !canCancelSelected) return null;
                return (
                  <View style={{ flexDirection: 'row', gap: 8, marginTop: 8 }}>
                    {canEditOrDelete && (
                      <TouchableOpacity
                        style={[
                          styles.confirmExitBtn,
                          { flex: 1, marginTop: 0, backgroundColor: palette.primarySoft },
                        ]}
                        onPress={() => onEdit(selectedPass)}
                        disabled={actionBusy}
                      >
                        <Ionicons name="create-outline" size={15} color={palette.primary} />
                        <Text style={[styles.confirmExitBtnText, { color: palette.primary }]}>
                          Edit
                        </Text>
                      </TouchableOpacity>
                    )}
                    {canCancelSelected && (
                      <TouchableOpacity
                        style={[
                          styles.confirmExitBtn,
                          { flex: 1, marginTop: 0, backgroundColor: palette.warning },
                        ]}
                        onPress={() => onCancel(selectedPass)}
                        disabled={actionBusy}
                      >
                        <Text style={styles.confirmExitBtnText}>Cancel Pass</Text>
                      </TouchableOpacity>
                    )}
                    {canEditOrDelete && (
                      <TouchableOpacity
                        style={[
                          styles.confirmExitBtn,
                          { width: 46, marginTop: 0, backgroundColor: palette.danger },
                        ]}
                        onPress={() => onDelete(selectedPass)}
                        disabled={actionBusy}
                        accessibilityLabel="Delete Exit Pass"
                      >
                        <Ionicons name="trash-outline" size={16} color={palette.onPrimary} />
                      </TouchableOpacity>
                    )}
                  </View>
                );
              })()}
            </ScrollView>
          )}
        </View>
      </View>
    </Modal>
  );
};

const createStyles = (palette: ThemePalette, fonts: ReturnType<typeof useThemeMode>['fonts']) =>
  StyleSheet.create({
    modalBg: {
      flex: 1,
      backgroundColor: 'rgba(15, 23, 42, 0.72)',
      justifyContent: 'center',
      padding: 16,
    },
    modalCard: {
      backgroundColor: palette.surface,
      borderRadius: 18,
      padding: 16,
      maxHeight: '88%',
      borderWidth: 1,
      borderColor: palette.border,
    },
    modalHeader: {
      flexDirection: 'row',
      justifyContent: 'space-between',
      alignItems: 'center',
      marginBottom: 10,
    },
    modalHeading: { fontSize: fonts.lg, fontWeight: fonts.weight.extrabold, color: palette.textPrimary },
    qrArea: { alignItems: 'center', marginBottom: 12 },
    qrQuietZone: {
      backgroundColor: QR_COLORS.background,
      padding: 12,
      borderRadius: 12,
      borderWidth: 1,
      borderColor: palette.border,
      marginBottom: 8,
    },
    qrHint: { fontSize: fonts.xs, color: palette.textSecondary, textAlign: 'center' },
    infoRow: {
      flexDirection: 'row',
      justifyContent: 'space-between',
      paddingVertical: 7,
      borderBottomWidth: 1,
      borderBottomColor: palette.border,
      gap: 10,
    },
    infoLabel: { fontSize: fonts.xs, fontWeight: fonts.weight.bold, color: palette.textMuted },
    infoVal: {
      fontSize: fonts.xs,
      fontWeight: fonts.weight.extrabold,
      color: palette.textPrimary,
      flex: 1,
      textAlign: 'right',
    },
    proofBox: {
      marginTop: 10,
      gap: 6,
      padding: 10,
      borderRadius: 10,
      backgroundColor: palette.surfaceSubtle,
      borderWidth: 1,
      borderColor: palette.border,
    },
    proofImage: { width: '100%', height: 150, borderRadius: 8 },
    docPreviewCard: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 10,
      padding: 10,
      borderRadius: 10,
      backgroundColor: palette.surface,
      borderWidth: 1,
      borderColor: palette.borderStrong,
    },
    docBadge: {
      width: 44,
      height: 44,
      borderRadius: 10,
      backgroundColor: palette.primarySoft,
      alignItems: 'center',
      justifyContent: 'center',
    },
    docBadgeText: { fontSize: 9, fontWeight: fonts.weight.black, color: palette.primary },
    docFileName: { fontSize: fonts.xs, fontWeight: fonts.weight.extrabold, color: palette.textPrimary },
    docMetaText: { fontSize: fonts.xxs, color: palette.textSecondary, marginTop: 1 },
    openDocSmallBtn: {
      paddingVertical: 6,
      paddingHorizontal: 10,
      borderRadius: 8,
      backgroundColor: palette.buttonBg,
    },
    openDocSmallBtnText: { fontSize: fonts.xxs, fontWeight: fonts.weight.extrabold, color: palette.onPrimary },
    proofActionBtn: {
      flex: 1,
      flexDirection: 'row',
      alignItems: 'center',
      justifyContent: 'center',
      gap: 5,
      height: 38,
      borderRadius: 9,
      backgroundColor: palette.primarySoft,
      borderWidth: 1,
      borderColor: palette.primary,
      paddingHorizontal: 8,
    },
    proofActionBtnText: { fontSize: fonts.xs, fontWeight: fonts.weight.extrabold, color: palette.primary },
    confirmExitBtn: {
      flexDirection: 'row',
      alignItems: 'center',
      justifyContent: 'center',
      gap: 6,
      height: 42,
      borderRadius: 10,
      backgroundColor: palette.buttonBg,
      marginTop: 12,
    },
    confirmExitBtnText: {
      color: palette.onPrimary,
      fontSize: fonts.xs,
      fontWeight: fonts.weight.extrabold,
    },
  });

export default GatePassDetailModal;
