// AttendSure Web - Authenticated Binary Report Download Helper
// File: D:\AttendSure_V3\web\src\utils\downloadExport.ts

import apiClient from '../api/client';
import { extractApiError } from '../api/routes';
import { triggerBlobDownload } from './reportExporters';

const parseFilenameFromDisposition = (headerValue: unknown, fallback: string): string => {
  const raw = String(headerValue || '');
  const match = /filename="?([^";\r\n]+)"?/i.exec(raw);
  if (match && match[1]) {
    return match[1].replace(/[\\/:*?"<>|]+/g, '_').trim() || fallback;
  }
  return fallback;
};

const parseReadableBlobError = async (
  blob: Blob,
  fallback = 'Could not download the file right now. Please try again.'
): Promise<string> => {
  try {
    const text = (await blob.text()).trim();
    if (!text) return fallback;
    try {
      const parsed = JSON.parse(text) as { message?: string; error?: string; detail?: string };
      const msg = parsed.message || parsed.error || parsed.detail;
      if (typeof msg === 'string' && msg.trim()) {
        return msg.trim().slice(0, 220);
      }
    } catch {
      // Not JSON — avoid exposing raw HTML or server tracebacks
      if (!/<[a-z][\s\S]*>/i.test(text) && !/traceback|exception|file ".*\.py"/i.test(text)) {
        return text.slice(0, 220);
      }
    }
  } catch {
    // Ignore read failures
  }
  return fallback;
};

/**
 * Downloads a PDF, CSV, or Excel (.xlsx) file directly from an authenticated /api/v1/ endpoint
 * without truncating to page 1 of pagination. Validates binary payload and decodes Blob error
 * responses so browsers and the Electron desktop app never save a broken file.
 */
export const downloadAuthenticatedExport = async (opts: {
  url: string;
  params?: Record<string, string | number | boolean | undefined | null>;
  fallbackFilename: string;
  expectedContentType?: string;
}): Promise<void> => {
  const cleanParams: Record<string, string | number | boolean> = { nocache: 1 };
  if (opts.params) {
    for (const [k, v] of Object.entries(opts.params)) {
      if (v !== undefined && v !== null && v !== '') {
        cleanParams[k] = v;
      }
    }
  }

  let response;
  try {
    response = await apiClient.get<Blob>(opts.url, {
      params: cleanParams,
      responseType: 'blob',
      timeout: 60000,
    });
  } catch (err: unknown) {
    const anyErr = err as { response?: { data?: unknown; status?: number } };
    if (anyErr?.response?.data instanceof Blob) {
      const msg = await parseReadableBlobError(
        anyErr.response.data,
        anyErr.response.status === 403
          ? 'You do not have permission to download this report.'
          : 'Could not download the report right now. Please try again.'
      );
      throw new Error(msg);
    }
    throw new Error(extractApiError(err, 'Could not download the report right now. Please try again.'));
  }

  const blob = response.data;
  const contentType = String(response.headers?.['content-type'] || '').toLowerCase();

  // If server returned JSON or HTML error payload inside a 200 Blob, surface a clear message
  if (contentType.includes('application/json') || contentType.includes('text/html')) {
    const msg = await parseReadableBlobError(
      blob,
      'The server returned an unexpected response instead of the report file. Please try again.'
    );
    throw new Error(msg);
  }

  if (!(blob instanceof Blob) || blob.size === 0) {
    throw new Error('The downloaded file was empty. Please try again.');
  }

  const wantsPdf =
    (opts.expectedContentType && opts.expectedContentType.toLowerCase().includes('application/pdf')) ||
    opts.fallbackFilename.toLowerCase().endsWith('.pdf');

  if (wantsPdf) {
    const headerText = await blob.slice(0, 4).text();
    if (!contentType.includes('application/pdf') || headerText !== '%PDF') {
      const fallbackMsg = await parseReadableBlobError(
        blob,
        'The server did not return a valid PDF document. Please try again.'
      );
      throw new Error(fallbackMsg);
    }
  }

  const filename = parseFilenameFromDisposition(
    response.headers?.['content-disposition'],
    opts.fallbackFilename
  );
  triggerBlobDownload(blob, filename);
};
