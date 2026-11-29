// AttendSure Web - Authenticated Binary Report Download Helper
// File: D:\AttendSure_V3\web\src\utils\downloadExport.ts

import apiClient from '../api/client';
import { triggerBlobDownload } from './reportExporters';

const parseFilenameFromDisposition = (headerValue: unknown, fallback: string): string => {
  const raw = String(headerValue || '');
  const match = /filename="?([^";\r\n]+)"?/i.exec(raw);
  if (match && match[1]) {
    return match[1].replace(/[\\/:*?"<>|]+/g, '_').trim() || fallback;
  }
  return fallback;
};

/**
 * Downloads a PDF, CSV, or Excel (.xlsx) file directly from an authenticated /api/v1/ endpoint
 * without truncating to page 1 of pagination.
 */
export const downloadAuthenticatedExport = async (opts: {
  url: string;
  params?: Record<string, string | number | boolean | undefined | null>;
  fallbackFilename: string;
}): Promise<void> => {
  const cleanParams: Record<string, string | number | boolean> = { nocache: 1 };
  if (opts.params) {
    for (const [k, v] of Object.entries(opts.params)) {
      if (v !== undefined && v !== null && v !== '') {
        cleanParams[k] = v;
      }
    }
  }

  const response = await apiClient.get<Blob>(opts.url, {
    params: cleanParams,
    responseType: 'blob',
    timeout: 60000,
  });

  const contentType = String(response.headers?.['content-type'] || '');
  // If server returned a JSON error payload inside a Blob, decode and surface it clearly
  if (contentType.includes('application/json')) {
    const text = await response.data.text();
    let msg = 'Could not download report right now.';
    try {
      const parsed = JSON.parse(text) as { message?: string; error?: string; detail?: string };
      msg = parsed.message || parsed.error || parsed.detail || msg;
    } catch {
      // Ignore parse errors
    }
    throw new Error(msg);
  }

  const filename = parseFilenameFromDisposition(
    response.headers?.['content-disposition'],
    opts.fallbackFilename
  );
  triggerBlobDownload(response.data, filename);
};
