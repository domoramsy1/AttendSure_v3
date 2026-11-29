// AttendSure Mobile - Server Address Configuration
// File: D:\AttendSure_V3\mobile\src\services\configService.ts

import { Platform } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';

export const SERVER_URL_STORAGE_KEY = 'attendsure_server_base_url';
const CUSTOM_SERVER_URL_KEY = 'attendsure_custom_server_url';
const CACHE_TTL_MS = 15 * 60 * 1000;

export const PRODUCTION_SERVER_URL = 'https://attendsure.tailfda8ed.ts.net';

const DANGEROUS_SCHEME_RE = /^(javascript|data|file|vbscript|blob|about):/i;
const ANY_SCHEME_RE = /^[a-z][a-z0-9+.-]*:/i;

function stripControlChars(value: string): string {
  return value.replace(/[\u0000-\u001F\u007F]/g, '').trim();
}

function normalizeAccidentalExpoUrl(raw: string): string {
  let s = stripControlChars(raw);
  s = s.replace(/^https?:\/\/exp:\/\//i, 'http://').replace(/^exp:\/\//i, 'http://');
  s = s.replace(/:8081:8000$/i, ':8000');
  return s;
}

export function isValidServerUrl(url?: string | null): boolean {
  if (!url || typeof url !== 'string') return false;
  const trimmed = normalizeAccidentalExpoUrl(url);
  if (!trimmed) return false;

  if (DANGEROUS_SCHEME_RE.test(trimmed)) return false;
  if (ANY_SCHEME_RE.test(trimmed) && !/^https?:\/\//i.test(trimmed)) {
    return false;
  }

  try {
    const normalized = /^https?:\/\//i.test(trimmed) ? trimmed : `https://${trimmed}`;
    const parsed = new URL(normalized);
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return false;
    if (!parsed.hostname || parsed.hostname === 'exp') return false;
    if (parsed.port && (!/^\d+$/.test(parsed.port) || Number(parsed.port) > 65535)) return false;
    return true;
  } catch {
    return false;
  }
}

export function cleanUrl(rawUrl?: string | null): string {
  if (!rawUrl || typeof rawUrl !== 'string') {
    return PRODUCTION_SERVER_URL;
  }

  const sanitized = normalizeAccidentalExpoUrl(rawUrl);
  if (!sanitized || DANGEROUS_SCHEME_RE.test(sanitized)) {
    return PRODUCTION_SERVER_URL;
  }
  if (ANY_SCHEME_RE.test(sanitized) && !/^https?:\/\//i.test(sanitized)) {
    return PRODUCTION_SERVER_URL;
  }

  let trimmed = sanitized
    .replace(/\/+$/, '')
    .replace(/\/api(\/v1)?$/i, '')
    .replace(/\/+$/, '');

  if (!/^https?:\/\//i.test(trimmed)) {
    trimmed = `https://${trimmed}`;
  }

  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
      return PRODUCTION_SERVER_URL;
    }
    if (!parsed.hostname || parsed.hostname === 'exp') {
      return PRODUCTION_SERVER_URL;
    }
    return trimmed;
  } catch {
    return PRODUCTION_SERVER_URL;
  }
}

export const sanitizeUrl = cleanUrl;

function getConfiguredProductionUrl(): string {
  const envUrl =
    process.env.EXPO_PUBLIC_API_BASE_URL ||
    process.env.EXPO_PUBLIC_API_URL ||
    '';

  if (envUrl && isValidServerUrl(envUrl)) {
    const cleaned = cleanUrl(envUrl);
    const isLocalOnly =
      cleaned.includes('127.0.0.1') ||
      cleaned.includes('localhost') ||
      cleaned.includes('10.0.2.2');
    if (!isLocalOnly || __DEV__) {
      return cleaned;
    }
  }

  return PRODUCTION_SERVER_URL;
}

export function getMetroHostIp(): string | null {
  if (!__DEV__) return null;
  try {
    const Constants = require('expo-constants').default;
    const hostUri =
      Constants?.expoConfig?.hostUri ||
      Constants?.manifest2?.extra?.expoGo?.debuggerHost ||
      Constants?.manifest?.debuggerHost ||
      Constants?.linkingUri;

    if (hostUri && typeof hostUri === 'string') {
      const cleaned = hostUri.replace(/^[a-z]+:\/\//i, '');
      const ip = cleaned.split(':')[0].split('/')[0];
      if (
        ip &&
        ip !== 'localhost' &&
        ip !== '127.0.0.1' &&
        !ip.includes('expo.dev') &&
        !ip.includes('expo.app') &&
        !ip.includes('ngrok')
      ) {
        return ip;
      }
    }
  } catch {}
  return null;
}

export function getCandidateServers(): string[] {
  const productionUrl = getConfiguredProductionUrl();

  // Installed APK builds always connect directly to the permanent school server
  if (!__DEV__) {
    return [productionUrl];
  }

  const candidates: string[] = [productionUrl];
  const metroIp = getMetroHostIp();
  if (metroIp && isValidServerUrl(`http://${metroIp}:8000`)) {
    candidates.unshift(cleanUrl(`http://${metroIp}:8000`));
  }

  if (Platform.OS === 'web') {
    candidates.push('http://127.0.0.1:8000');
  }

  return Array.from(new Set(candidates.filter((u) => Boolean(u && isValidServerUrl(u)))));
}

export function getDefaultBaseUrl(): string {
  return getCandidateServers()[0] || PRODUCTION_SERVER_URL;
}

export const DEFAULT_SERVER_URL = getDefaultBaseUrl();

let cachedUrl: string | null = null;
let lastCacheTime = 0;
let inFlightDiscoveryPromise: Promise<string> | null = null;

export function invalidateServerCache(): void {
  cachedUrl = null;
  lastCacheTime = 0;
  inFlightDiscoveryPromise = null;
}

export function markServerReachable(url?: string | null): void {
  if (url && isValidServerUrl(url)) {
    cachedUrl = cleanUrl(url);
    lastCacheTime = Date.now();
  } else if (cachedUrl) {
    lastCacheTime = Date.now();
  }
}

const LEGACY_STORAGE_PURGE_KEY = 'attendsure_v3_purged_legacy_55555';

export async function purgeLegacySchoolCacheOnce(): Promise<void> {
  try {
    const alreadyPurged = await AsyncStorage.getItem(LEGACY_STORAGE_PURGE_KEY);
    if (alreadyPurged === 'true') return;

    const cachedSchoolRaw = await AsyncStorage.getItem('attendsure_cached_school');
    const cachedProfileRaw = await AsyncStorage.getItem('attendsure_cached_school_profile');
    const combined = `${cachedSchoolRaw || ''} ${cachedProfileRaw || ''}`.toLowerCase();

    if (combined.includes('55555') || combined.includes('lapasan')) {
      await AsyncStorage.multiRemove([
        'attendsure_cached_school',
        'attendsure_cached_school_profile',
        'attendsure_cached_sections',
        'attendsure_cached_dtr',
        'attendsure_cached_geofence',
        'attendsure_offline_queue',
        'attendsure_offline_qr_scans',
        'attendsure_user_profile',
        'attendsure_user',
        'user_token',
        'attendsure_token',
        SERVER_URL_STORAGE_KEY,
        CUSTOM_SERVER_URL_KEY,
      ]);
    }

    await AsyncStorage.multiRemove([SERVER_URL_STORAGE_KEY, CUSTOM_SERVER_URL_KEY]);
    await AsyncStorage.setItem(LEGACY_STORAGE_PURGE_KEY, 'true');
  } catch {}
}

async function runServerDiscovery(): Promise<string> {
  await purgeLegacySchoolCacheOnce();

  // Installed APK builds always use the locked school server address immediately
  if (!__DEV__) {
    const lockedUrl = getConfiguredProductionUrl();
    cachedUrl = lockedUrl;
    lastCacheTime = Date.now();
    AsyncStorage.setItem(SERVER_URL_STORAGE_KEY, lockedUrl).catch(() => {});
    return lockedUrl;
  }

  const candidates = getCandidateServers();
  if (candidates.length === 0) {
    cachedUrl = PRODUCTION_SERVER_URL;
    lastCacheTime = Date.now();
    return cachedUrl;
  }

  const probeServer = async (
    targetUrl: string,
    externalController?: AbortController
  ): Promise<string> => {
    const controller = externalController || new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 2800);
    try {
      const res = await fetch(`${targetUrl}/api/v1/health/db/`, {
        method: 'GET',
        headers: { Accept: 'application/json' },
        signal: controller.signal,
      });
      if (res.status >= 200 && res.status < 400) return targetUrl;
      throw new Error(`Status ${res.status}`);
    } finally {
      clearTimeout(timeoutId);
    }
  };

  const activeControllers: AbortController[] = [];
  const abortAllProbes = () => {
    activeControllers.forEach((ctrl) => {
      try {
        ctrl.abort();
      } catch {}
    });
  };

  try {
    const fastestUrl = await Promise.any(
      candidates.map((url) => {
        const ctrl = new AbortController();
        activeControllers.push(ctrl);
        return probeServer(url, ctrl);
      })
    );
    abortAllProbes();
    cachedUrl = fastestUrl;
    lastCacheTime = Date.now();
    AsyncStorage.setItem(SERVER_URL_STORAGE_KEY, fastestUrl).catch(() => {});
    return fastestUrl;
  } catch {
    abortAllProbes();
    const fallback = getConfiguredProductionUrl();
    cachedUrl = fallback;
    lastCacheTime = Date.now();
    return fallback;
  }
}

export async function resolveFastestServer(): Promise<string> {
  if (inFlightDiscoveryPromise) {
    return inFlightDiscoveryPromise;
  }
  const discovery = runServerDiscovery().finally(() => {
    if (inFlightDiscoveryPromise === discovery) {
      inFlightDiscoveryPromise = null;
    }
  });
  inFlightDiscoveryPromise = discovery;
  return discovery;
}

export async function getServerBaseUrl(): Promise<string> {
  if (cachedUrl && Date.now() - lastCacheTime < CACHE_TTL_MS) {
    return cachedUrl;
  }
  return resolveFastestServer();
}

export async function setServerBaseUrl(newUrl: string): Promise<boolean> {
  if (!__DEV__) {
    return false;
  }
  if (!isValidServerUrl(newUrl)) {
    throw new Error('Please enter a valid web address starting with http:// or https://.');
  }
  const cleaned = cleanUrl(newUrl);
  try {
    await AsyncStorage.multiSet([
      [SERVER_URL_STORAGE_KEY, cleaned],
      [CUSTOM_SERVER_URL_KEY, cleaned],
    ]);
    cachedUrl = cleaned;
    lastCacheTime = Date.now();
    return true;
  } catch {
    return false;
  }
}

export async function resetServerBaseUrl(): Promise<void> {
  await AsyncStorage.multiRemove([SERVER_URL_STORAGE_KEY, CUSTOM_SERVER_URL_KEY]).catch(
    () => {}
  );
  invalidateServerCache();
}

export async function buildApiUrl(endpoint: string): Promise<string> {
  const base = await getServerBaseUrl();
  const safePath = stripControlChars(endpoint).replace(/\.\.\//g, '');
  const cleanEndpoint = safePath.startsWith('/') ? safePath : `/${safePath}`;
  return `${base}/api${cleanEndpoint}`;
}

export async function testServerConnection(
  testUrl?: string
): Promise<{ ok: boolean; message: string; pingMs: number }> {
  if (testUrl !== undefined && !isValidServerUrl(testUrl)) {
    return {
      ok: false,
      message: 'Please enter a valid school server web address starting with http:// or https://.',
      pingMs: 0,
    };
  }

  const target = cleanUrl(testUrl || cachedUrl || getDefaultBaseUrl());
  const startTime = Date.now();
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 3000);

  try {
    const response = await fetch(`${target}/api/v1/health/db/`, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      signal: controller.signal,
    });

    const pingMs = Date.now() - startTime;
    if (response.status >= 200 && response.status < 400) {
      return { ok: true, message: `Connected to school server (${pingMs}ms)`, pingMs };
    }
    return { ok: false, message: `School server replied with status ${response.status}`, pingMs };
  } catch (err: unknown) {
    const pingMs = Date.now() - startTime;
    const isAbort =
      err !== null &&
      typeof err === 'object' &&
      'name' in err &&
      (err as { name?: string }).name === 'AbortError';
    return {
      ok: false,
      message: isAbort
        ? 'Connection timed out. Please check your internet connection and try again.'
        : 'Could not reach the school server. Please check your internet connection and try again.',
      pingMs,
    };
  } finally {
    clearTimeout(timeoutId);
  }
}

export default {
  getServerBaseUrl,
  setServerBaseUrl,
  resetServerBaseUrl,
  resolveFastestServer,
  invalidateServerCache,
  testServerConnection,
  buildApiUrl,
  isValidServerUrl,
  cleanUrl,
  sanitizeUrl,
  getDefaultBaseUrl,
  SERVER_URL_STORAGE_KEY,
  DEFAULT_SERVER_URL,
  PRODUCTION_SERVER_URL,
};