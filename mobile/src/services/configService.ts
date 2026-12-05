// AttendSure Mobile - Server Address Configuration
// File: D:\AttendSure_V3\mobile\src\services\configService.ts

import { Platform } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { syncServerClockFromHeaders } from '../utils/formatters';

export const SERVER_URL_STORAGE_KEY = 'attendsure_server_base_url';
const CUSTOM_SERVER_URL_KEY = 'attendsure_custom_server_url';
const CACHE_TTL_MS = 15 * 60 * 1000;

export const PRODUCTION_SERVER_URL = 'https://attendsure.tailfda8ed.ts.net';

const DANGEROUS_SCHEME_RE = /^(javascript|data|file|vbscript|blob|about):/i;
const ANY_SCHEME_RE = /^[a-z][a-z0-9+.-]*:/i;
const IPV4_LITERAL_RE = /^(?:\d{1,3}\.){3}\d{1,3}$/;
const FQDN_RE =
  /^(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/i;
const PRIVATE_OR_LOCAL_SUFFIXES = [
  '.local',
  '.localhost',
  '.internal',
  '.lan',
  '.home',
  '.home.arpa',
  '.arpa',
  '.localdomain',
  '.intranet',
  '.corp',
];

export interface ServerUrlValidationResult {
  ok: boolean;
  normalized?: string;
  error?: string;
}

function stripControlChars(value: string): string {
  return value.replace(/[\u0000-\u001F\u007F]/g, '').trim();
}

function normalizeAccidentalExpoUrl(raw: string): string {
  let s = stripControlChars(raw);
  s = s.replace(/^https?:\/\/exp:\/\//i, 'http://').replace(/^exp:\/\//i, 'http://');
  s = s.replace(/:8081:8000$/i, ':8000');
  return s;
}

function isPrivateOrLocalHostname(hostname: string): boolean {
  const host = hostname.trim().toLowerCase().replace(/^\[|\]$/g, '');
  if (!host || host === 'localhost' || host === 'exp' || host === '0.0.0.0') {
    return true;
  }
  if (host.includes(':')) {
    // Reject all raw IPv6 literals (loopback ::1, link-local fe80::, ULA fc00::/7, etc.) in production
    return true;
  }
  if (IPV4_LITERAL_RE.test(host)) {
    // Reject all raw IPv4 addresses in production (use a verified HTTPS domain name)
    return true;
  }
  return PRIVATE_OR_LOCAL_SUFFIXES.some((suffix) => host.endsWith(suffix));
}

/**
 * Strictly validates a production school server address:
 * - HTTPS only (no plaintext HTTP)
 * - Valid public domain name (no raw IP addresses, localhost, or private suffixes)
 * - No embedded username/password, query string, hash, or unexpected path
 */
export function validateProductionServerUrl(rawUrl?: string | null): ServerUrlValidationResult {
  if (!rawUrl || typeof rawUrl !== 'string') {
    return {
      ok: false,
      error: 'Please enter the school server web address starting with https://.',
    };
  }

  const trimmed = stripControlChars(rawUrl);
  if (!trimmed || /\s/.test(trimmed)) {
    return {
      ok: false,
      error: 'The school server address cannot be empty or contain spaces.',
    };
  }
  if (DANGEROUS_SCHEME_RE.test(trimmed)) {
    return {
      ok: false,
      error: 'That web address format is not allowed. Use an https:// school domain.',
    };
  }
  if (!/^https:\/\//i.test(trimmed)) {
    return {
      ok: false,
      error: 'In production, the school server address must start with https://.',
    };
  }

  const withoutApiSuffix = trimmed
    .replace(/\/+$/, '')
    .replace(/\/api(\/v1)?$/i, '')
    .replace(/\/+$/, '');

  let parsed: URL;
  try {
    parsed = new URL(withoutApiSuffix);
  } catch {
    return {
      ok: false,
      error: 'Please enter a valid HTTPS domain such as https://macasandig.attendsure.com.ph.',
    };
  }

  if (parsed.protocol !== 'https:') {
    return {
      ok: false,
      error: 'In production, the school server address must use HTTPS.',
    };
  }
  if (parsed.username || parsed.password) {
    return {
      ok: false,
      error: 'The server address cannot include a username or password.',
    };
  }
  if (parsed.search || parsed.hash || (parsed.pathname && parsed.pathname !== '/')) {
    return {
      ok: false,
      error: 'Enter only the main school server address (for example: https://macasandig.attendsure.com.ph).',
    };
  }
  if (parsed.port) {
    const portNum = Number(parsed.port);
    if (!/^\d+$/.test(parsed.port) || portNum < 1 || portNum > 65535) {
      return {
        ok: false,
        error: 'The port number in the server address is not valid.',
      };
    }
  }

  const hostname = parsed.hostname.toLowerCase();
  if (isPrivateOrLocalHostname(hostname)) {
    return {
      ok: false,
      error: 'Local, private, or numeric IP addresses cannot be used in production. Enter a valid HTTPS domain.',
    };
  }
  if (!FQDN_RE.test(hostname)) {
    return {
      ok: false,
      error: 'Please enter a valid domain name such as https://macasandig.attendsure.com.ph.',
    };
  }

  const normalizedPort = parsed.port && parsed.port !== '443' ? `:${parsed.port}` : '';
  return {
    ok: true,
    normalized: `https://${hostname}${normalizedPort}`,
  };
}

export function isValidProductionServerUrl(url?: string | null): boolean {
  return validateProductionServerUrl(url).ok;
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

  if (envUrl) {
    if (!__DEV__) {
      const checked = validateProductionServerUrl(envUrl);
      if (checked.ok && checked.normalized) {
        return checked.normalized;
      }
    } else if (isValidServerUrl(envUrl)) {
      return cleanUrl(envUrl);
    }
  }

  return PRODUCTION_SERVER_URL;
}

export function getDefaultProductionUrl(): string {
  return getConfiguredProductionUrl();
}

export async function hasCustomServerOverride(): Promise<boolean> {
  try {
    const saved = await AsyncStorage.getItem(CUSTOM_SERVER_URL_KEY);
    if (!saved) return false;
    return __DEV__ ? isValidServerUrl(saved) : isValidProductionServerUrl(saved);
  } catch {
    return false;
  }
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

  // Installed APK builds use a strictly validated custom HTTPS domain override if configured by an admin,
  // otherwise they connect directly to EXPO_PUBLIC_API_BASE_URL or the fallback school server.
  if (!__DEV__) {
    try {
      const customOverride = await AsyncStorage.getItem(CUSTOM_SERVER_URL_KEY);
      if (customOverride) {
        const checked = validateProductionServerUrl(customOverride);
        if (checked.ok && checked.normalized) {
          cachedUrl = checked.normalized;
          lastCacheTime = Date.now();
          AsyncStorage.setItem(SERVER_URL_STORAGE_KEY, checked.normalized).catch(() => {});
          return checked.normalized;
        }
        await AsyncStorage.removeItem(CUSTOM_SERVER_URL_KEY).catch(() => {});
      }
    } catch {}

    const defaultUrl = getConfiguredProductionUrl();
    cachedUrl = defaultUrl;
    lastCacheTime = Date.now();
    AsyncStorage.setItem(SERVER_URL_STORAGE_KEY, defaultUrl).catch(() => {});
    return defaultUrl;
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
      syncServerClockFromHeaders(res.headers);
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
  let normalized: string;
  if (!__DEV__) {
    const validation = validateProductionServerUrl(newUrl);
    if (!validation.ok || !validation.normalized) {
      throw new Error(
        validation.error ||
          'Please enter a valid public HTTPS school server address (for example: https://macasandig.attendsure.com.ph).'
      );
    }
    normalized = validation.normalized;
  } else {
    if (!isValidServerUrl(newUrl)) {
      throw new Error('Please enter a valid web address starting with http:// or https://.');
    }
    normalized = cleanUrl(newUrl);
  }

  try {
    await AsyncStorage.multiSet([
      [SERVER_URL_STORAGE_KEY, normalized],
      [CUSTOM_SERVER_URL_KEY, normalized],
    ]);
    cachedUrl = normalized;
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
  let target: string;
  if (testUrl !== undefined) {
    if (!__DEV__) {
      const checked = validateProductionServerUrl(testUrl);
      if (!checked.ok || !checked.normalized) {
        return {
          ok: false,
          message:
            checked.error ||
            'Please enter a valid HTTPS school server address (for example: https://macasandig.attendsure.com.ph).',
          pingMs: 0,
        };
      }
      target = checked.normalized;
    } else {
      if (!isValidServerUrl(testUrl)) {
        return {
          ok: false,
          message: 'Please enter a valid school server web address starting with http:// or https://.',
          pingMs: 0,
        };
      }
      target = cleanUrl(testUrl);
    }
  } else {
    target = cleanUrl(cachedUrl || getDefaultBaseUrl());
  }
  const startTime = Date.now();
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 3000);

  try {
    const response = await fetch(`${target}/api/v1/health/db/`, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      signal: controller.signal,
    });
    syncServerClockFromHeaders(response.headers);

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
  isValidProductionServerUrl,
  validateProductionServerUrl,
  getDefaultProductionUrl,
  hasCustomServerOverride,
  cleanUrl,
  sanitizeUrl,
  getDefaultBaseUrl,
  SERVER_URL_STORAGE_KEY,
  DEFAULT_SERVER_URL,
  PRODUCTION_SERVER_URL,
};