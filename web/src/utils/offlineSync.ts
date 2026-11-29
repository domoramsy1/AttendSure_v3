// AttendSure Web - Desktop Offline QR Queue, Local Class List Cache & Auto-Sync Engine
// File: D:\AttendSure_V3\web\src\utils\offlineSync.ts

import { useEffect, useState } from 'react';
import apiClient, { invalidateApiCache } from '../api/client';
import { API_ROUTES } from '../api/routes';

export const DESKTOP_OFFLINE_QUEUE_KEY = 'attendsure_offline_qr_queue';
export const DESKTOP_CLASS_LIST_CACHE_KEY = 'attendsure_cached_class_lists_v1';
const SYNC_EVENT_NAME = 'attendsure:desktop-sync-changed';
const MAX_BATCH_SIZE = 500;
const AUTO_RETRY_INTERVAL_MS = 15000;

export interface CachedDesktopStudent {
  student_id: number;
  lrn: string;
  full_name: string;
  photo_url?: string | null;
  qr_token?: string;
  qr_payload?: string;
}

export interface CachedDesktopClassPeriod {
  id: number;
  schedule_id?: number | null;
  section_id?: number | null;
  name: string;
  section_name?: string;
  grade_level: string;
  subject_code: string;
  subject_title: string;
  time_display: string;
  day_of_week?: string;
  students?: CachedDesktopStudent[];
}

export interface DesktopOfflineScanEntry {
  client_event_id: string;
  client_scan_uuid: string;
  qr_token: string;
  period_id: number | null;
  student_lrn?: string;
  student_name?: string;
  section_name?: string;
  scan_type: 'CLASS_QR';
  scanned_at: string;
}

export interface LocalQrCheckResult {
  ok: boolean;
  reason?: string;
  matchedStudent?: CachedDesktopStudent | null;
  matchedSectionName?: string;
  inSelectedPeriod: boolean;
}

export interface DesktopSyncSummary {
  syncedCount: number;
  alreadySyncedCount: number;
  rejectedCount: number;
  remainingCount: number;
  offline: boolean;
  firstRejectionReason?: string;
}

export interface DesktopSyncStatus {
  isOnline: boolean;
  isSyncing: boolean;
  pendingCount: number;
  lastSyncedAt: string | null;
}

let syncInFlight: Promise<DesktopSyncSummary> | null = null;
let lastSyncedTimestamp: string | null = null;
let autoSyncStarted = false;
let retryIntervalId: ReturnType<typeof setInterval> | null = null;

export function generateClientEventId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    const v = c === 'x' ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

function getLocalDateStamp(iso: string): string {
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return '';
  const y = dt.getFullYear();
  const m = String(dt.getMonth() + 1).padStart(2, '0');
  const d = String(dt.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

function emitSyncStateChanged(): void {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent(SYNC_EVENT_NAME));
  }
}

export function loadDesktopOfflineQueue(): DesktopOfflineScanEntry[] {
  try {
    const raw = localStorage.getItem(DESKTOP_OFFLINE_QUEUE_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed
      .filter((item): item is Record<string, unknown> => Boolean(item && typeof item === 'object'))
      .map((item) => {
        const eventId = String(
          item.client_event_id || item.client_scan_uuid || generateClientEventId()
        ).trim();
        return {
          client_event_id: eventId,
          client_scan_uuid: eventId,
          qr_token: String(item.qr_token || '').trim(),
          period_id:
            item.period_id !== null && item.period_id !== undefined && Number(item.period_id) > 0
              ? Number(item.period_id)
              : null,
          student_lrn: item.student_lrn ? String(item.student_lrn) : undefined,
          student_name: item.student_name ? String(item.student_name) : undefined,
          section_name: item.section_name ? String(item.section_name) : undefined,
          scan_type: 'CLASS_QR' as const,
          scanned_at: String(item.scanned_at || new Date().toISOString()),
        };
      })
      .filter((item) => Boolean(item.qr_token));
  } catch {
    return [];
  }
}

function saveDesktopOfflineQueue(entries: DesktopOfflineScanEntry[]): void {
  try {
    if (entries.length > 0) {
      localStorage.setItem(DESKTOP_OFFLINE_QUEUE_KEY, JSON.stringify(entries));
    } else {
      localStorage.removeItem(DESKTOP_OFFLINE_QUEUE_KEY);
    }
  } catch {
    // Storage quota error should never crash the scanner
  }
  emitSyncStateChanged();
}

export function enqueueDesktopOfflineScan(params: {
  qr_token: string;
  period_id: number | null;
  student_lrn?: string;
  student_name?: string;
  section_name?: string;
  scanned_at?: string;
  client_event_id?: string;
}): { entry: DesktopOfflineScanEntry; queue: DesktopOfflineScanEntry[]; alreadyQueued: boolean } {
  const current = loadDesktopOfflineQueue();
  const scannedAt = params.scanned_at || new Date().toISOString();
  const scanDay = getLocalDateStamp(scannedAt);
  const eventId = (params.client_event_id || generateClientEventId()).trim();

  const existingDuplicate = current.find(
    (item) =>
      item.client_event_id === eventId ||
      (item.qr_token === params.qr_token &&
        item.period_id === params.period_id &&
        getLocalDateStamp(item.scanned_at) === scanDay)
  );

  if (existingDuplicate) {
    return { entry: existingDuplicate, queue: current, alreadyQueued: true };
  }

  const nextEntry: DesktopOfflineScanEntry = {
    client_event_id: eventId,
    client_scan_uuid: eventId,
    qr_token: params.qr_token,
    period_id: params.period_id && params.period_id > 0 ? params.period_id : null,
    student_lrn: params.student_lrn,
    student_name: params.student_name,
    section_name: params.section_name,
    scan_type: 'CLASS_QR',
    scanned_at: scannedAt,
  };

  const nextQueue = [...current, nextEntry];
  saveDesktopOfflineQueue(nextQueue);
  return { entry: nextEntry, queue: nextQueue, alreadyQueued: false };
}

export function loadCachedDesktopClassLists(): CachedDesktopClassPeriod[] {
  try {
    const raw = localStorage.getItem(DESKTOP_CLASS_LIST_CACHE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as { periods?: CachedDesktopClassPeriod[] } | CachedDesktopClassPeriod[];
    const list = Array.isArray(parsed) ? parsed : Array.isArray(parsed?.periods) ? parsed.periods : [];
    return list.filter((p) => p && Number(p.id) > 0);
  } catch {
    return [];
  }
}

export function cacheDesktopClassLists(periods: CachedDesktopClassPeriod[]): void {
  try {
    const cleaned = periods.filter((p) => p && Number(p.id) > 0);
    localStorage.setItem(
      DESKTOP_CLASS_LIST_CACHE_KEY,
      JSON.stringify({
        cached_at: new Date().toISOString(),
        periods: cleaned,
      })
    );
  } catch {
    // Keep going safely if browser storage is full
  }
}

export async function refreshDesktopClassListCache(
  signal?: AbortSignal
): Promise<CachedDesktopClassPeriod[]> {
  try {
    const res = await apiClient.get<CachedDesktopClassPeriod[]>(API_ROUTES.attendance.classes, {
      signal,
      timeout: 8000,
    });
    const rawList = Array.isArray(res.data) ? res.data : [];
    const valid = rawList.filter((p) => p && Number(p.id) > 0);
    if (valid.length > 0) {
      cacheDesktopClassLists(valid);
    }
    return valid;
  } catch {
    return loadCachedDesktopClassLists();
  }
}

/**
 * Validates a scanned QR payload offline against AttendSure's signed format
 * and the teacher's locally cached class lists.
 */
export function verifyDesktopQrLocallyOffline(
  rawQr: string,
  selectedPeriodId: number | null
): LocalQrCheckResult {
  const clean = String(rawQr || '').trim();
  if (!clean.startsWith('ATTENDSURE:')) {
    return {
      ok: false,
      reason: 'This is not an official AttendSure student QR ID.',
      inSelectedPeriod: false,
    };
  }

  const body = clean.slice('ATTENDSURE:'.length);
  const pipeIdx = body.indexOf('|');
  const colonIdx = body.lastIndexOf(':');
  if (pipeIdx <= 0 || colonIdx <= pipeIdx + 1 || colonIdx >= body.length - 4) {
    return {
      ok: false,
      reason: 'This student QR ID appears damaged or incomplete.',
      inSelectedPeriod: false,
    };
  }

  const extractedLrn = body.slice(0, pipeIdx).trim();
  const cachedPeriods = loadCachedDesktopClassLists();
  if (cachedPeriods.length === 0) {
    return {
      ok: true,
      matchedStudent: extractedLrn
        ? { student_id: 0, lrn: extractedLrn, full_name: `Student (LRN ${extractedLrn})` }
        : null,
      inSelectedPeriod: true,
    };
  }

  const findStudentInPeriod = (period: CachedDesktopClassPeriod): CachedDesktopStudent | null => {
    const students = Array.isArray(period.students) ? period.students : [];
    return (
      students.find(
        (st) =>
          (st.qr_payload && st.qr_payload === clean) ||
          (st.lrn && st.qr_token && body.startsWith(`${st.lrn}|${st.qr_token}:`))
      ) || null
    );
  };

  if (selectedPeriodId && selectedPeriodId > 0) {
    const activePeriod = cachedPeriods.find(
      (p) => Number(p.id) === selectedPeriodId || Number(p.schedule_id) === selectedPeriodId
    );
    if (activePeriod) {
      const directMatch = findStudentInPeriod(activePeriod);
      if (directMatch) {
        return {
          ok: true,
          matchedStudent: directMatch,
          matchedSectionName: activePeriod.section_name || activePeriod.name,
          inSelectedPeriod: true,
        };
      }
    }
  }

  for (const period of cachedPeriods) {
    const otherMatch = findStudentInPeriod(period);
    if (otherMatch) {
      const otherSection = period.section_name || period.name || 'another class list';
      if (selectedPeriodId && selectedPeriodId > 0) {
        return {
          ok: false,
          matchedStudent: otherMatch,
          matchedSectionName: otherSection,
          inSelectedPeriod: false,
          reason: `${otherMatch.full_name} belongs to ${otherSection}, not the selected class period.`,
        };
      }
      return {
        ok: true,
        matchedStudent: otherMatch,
        matchedSectionName: otherSection,
        inSelectedPeriod: true,
      };
    }
  }

  // Signed AttendSure format not yet in local cache (e.g., recently enrolled); save for server verification
  return {
    ok: true,
    matchedStudent: extractedLrn
      ? { student_id: 0, lrn: extractedLrn, full_name: `Student (LRN ${extractedLrn})` }
      : null,
    inSelectedPeriod: true,
  };
}

interface ServerOfflineItemResult {
  client_event_id?: string | null;
  client_scan_uuid?: string | null;
  status?: 'synced' | 'already_synced' | 'rejected';
  reason?: string;
}

interface ServerOfflineSyncResponse {
  synced_count?: number;
  already_synced_count?: number;
  duplicate_count?: number;
  rejected_count?: number;
  synced_at?: string;
  results?: ServerOfflineItemResult[];
}

function hasActiveAuthSession(): boolean {
  if (typeof localStorage === 'undefined') return false;
  return Boolean(
    localStorage.getItem('attendsure_access') || localStorage.getItem('attendsure_token')
  );
}

export async function checkDesktopServerHealth(): Promise<boolean> {
  if (typeof navigator !== 'undefined' && !navigator.onLine) {
    return false;
  }
  try {
    const res = await apiClient.get<{ ok?: boolean; status?: string; database?: string }>(
      API_ROUTES.health.db,
      { params: { nocache: 1 }, timeout: 5000 }
    );
    const healthy =
      res.status >= 200 &&
      res.status < 300 &&
      (res.data?.ok === true || res.data?.status === 'CONNECTED' || res.data?.database === 'CONNECTED');
    if (healthy && typeof window !== 'undefined') {
      window.dispatchEvent(new CustomEvent('attendsure:server-online'));
    }
    return healthy;
  } catch {
    return false;
  }
}

export async function syncDesktopOfflineQueue(): Promise<DesktopSyncSummary> {
  if (syncInFlight) return syncInFlight;

  const initialQueue = loadDesktopOfflineQueue();
  if (initialQueue.length === 0) {
    return {
      syncedCount: 0,
      alreadySyncedCount: 0,
      rejectedCount: 0,
      remainingCount: 0,
      offline: typeof navigator !== 'undefined' ? !navigator.onLine : false,
    };
  }

  if (!hasActiveAuthSession() || (typeof navigator !== 'undefined' && !navigator.onLine)) {
    return {
      syncedCount: 0,
      alreadySyncedCount: 0,
      rejectedCount: 0,
      remainingCount: initialQueue.length,
      offline: true,
    };
  }

  syncInFlight = (async () => {
    emitSyncStateChanged();
    const batch = initialQueue.slice(0, MAX_BATCH_SIZE);
    const payloadScans = batch.map((entry) => ({
      client_event_id: entry.client_event_id,
      client_scan_uuid: entry.client_event_id,
      qr_token: entry.qr_token,
      period_id: entry.period_id,
      student_lrn: entry.student_lrn,
      scan_type: entry.scan_type,
      scanned_at: entry.scanned_at,
    }));

    try {
      const res = await apiClient.post<ServerOfflineSyncResponse>(
        API_ROUTES.attendance.offlineSync,
        { scans: payloadScans },
        { timeout: 10000 }
      );
      const data = res.data || {};
      const itemResults = Array.isArray(data.results) ? data.results : [];

      const confirmedIds = new Set<string>();
      const rejectedIds = new Set<string>();
      let firstRejectionReason: string | undefined;

      if (itemResults.length > 0) {
        for (const item of itemResults) {
          const id = String(item.client_event_id || item.client_scan_uuid || '').trim();
          if (!id) continue;
          if (item.status === 'synced' || item.status === 'already_synced') {
            confirmedIds.add(id);
          } else if (item.status === 'rejected') {
            rejectedIds.add(id);
            if (!firstRejectionReason && item.reason) {
              firstRejectionReason = item.reason;
            }
          }
        }
      } else {
        // Fallback for any legacy backend response without per-item results
        for (const entry of batch) {
          confirmedIds.add(entry.client_event_id);
        }
      }

      const removableIds = new Set<string>([...confirmedIds, ...rejectedIds]);
      const latestQueue = loadDesktopOfflineQueue();
      const stillPending = latestQueue.filter((entry) => !removableIds.has(entry.client_event_id));
      saveDesktopOfflineQueue(stillPending);

      const syncedCount = Number(data.synced_count ?? 0);
      const alreadySyncedCount = Number(data.already_synced_count ?? data.duplicate_count ?? 0);
      const rejectedCount = Number(data.rejected_count ?? rejectedIds.size);

      if (syncedCount > 0 || alreadySyncedCount > 0) {
        lastSyncedTimestamp = data.synced_at || new Date().toISOString();
        invalidateApiCache();
        window.dispatchEvent(new CustomEvent('attendsure:attendance-updated'));
      }

      return {
        syncedCount,
        alreadySyncedCount,
        rejectedCount,
        remainingCount: stillPending.length,
        offline: false,
        firstRejectionReason,
      };
    } catch {
      const currentCount = loadDesktopOfflineQueue().length;
      return {
        syncedCount: 0,
        alreadySyncedCount: 0,
        rejectedCount: 0,
        remainingCount: currentCount,
        offline: true,
      };
    } finally {
      syncInFlight = null;
      emitSyncStateChanged();
    }
  })();

  return syncInFlight;
}

export function startDesktopAutoSync(): void {
  if (autoSyncStarted || typeof window === 'undefined') return;
  autoSyncStarted = true;

  const attemptHealthyAutoSync = async (refreshLists = false) => {
    if (!navigator.onLine || !hasActiveAuthSession()) return;
    const healthy = await checkDesktopServerHealth();
    if (!healthy) return;
    if (loadDesktopOfflineQueue().length > 0 && !syncInFlight) {
      await syncDesktopOfflineQueue();
    }
    if (refreshLists) {
      void refreshDesktopClassListCache();
    }
  };

  const handleOnline = () => {
    emitSyncStateChanged();
    void attemptHealthyAutoSync(true);
  };

  const handleOffline = () => {
    emitSyncStateChanged();
  };

  const handleStorage = (event: StorageEvent) => {
    if (event.key === DESKTOP_OFFLINE_QUEUE_KEY) {
      emitSyncStateChanged();
    }
  };

  window.addEventListener('online', handleOnline);
  window.addEventListener('offline', handleOffline);
  window.addEventListener('storage', handleStorage);

  if (retryIntervalId) clearInterval(retryIntervalId);
  retryIntervalId = setInterval(() => {
    if (navigator.onLine && loadDesktopOfflineQueue().length > 0 && !syncInFlight) {
      void attemptHealthyAutoSync(false);
    }
  }, AUTO_RETRY_INTERVAL_MS);

  if (navigator.onLine && loadDesktopOfflineQueue().length > 0) {
    void attemptHealthyAutoSync(false);
  }
}

export function useDesktopSyncStatus(serverOnlineHint = true): DesktopSyncStatus & {
  syncNow: () => Promise<DesktopSyncSummary>;
} {
  const [browserOnline, setBrowserOnline] = useState<boolean>(() =>
    typeof navigator !== 'undefined' ? navigator.onLine : true
  );
  const [pendingCount, setPendingCount] = useState<number>(() => loadDesktopOfflineQueue().length);
  const [isSyncing, setIsSyncing] = useState<boolean>(() => Boolean(syncInFlight));
  const [lastSyncedAt, setLastSyncedAt] = useState<string | null>(() => lastSyncedTimestamp);

  useEffect(() => {
    startDesktopAutoSync();

    const syncUi = () => {
      setBrowserOnline(typeof navigator !== 'undefined' ? navigator.onLine : true);
      setPendingCount(loadDesktopOfflineQueue().length);
      setIsSyncing(Boolean(syncInFlight));
      setLastSyncedAt(lastSyncedTimestamp);
    };

    syncUi();
    window.addEventListener(SYNC_EVENT_NAME, syncUi);
    window.addEventListener('online', syncUi);
    window.addEventListener('offline', syncUi);
    return () => {
      window.removeEventListener(SYNC_EVENT_NAME, syncUi);
      window.removeEventListener('online', syncUi);
      window.removeEventListener('offline', syncUi);
    };
  }, []);

  return {
    isOnline: browserOnline && serverOnlineHint,
    isSyncing,
    pendingCount,
    lastSyncedAt,
    syncNow: syncDesktopOfflineQueue,
  };
}
