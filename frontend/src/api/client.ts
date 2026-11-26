import { t } from '../i18n';

/** Error with a user-safe Hebrew message. `code` matches the server's error codes. */
export class ApiError extends Error {
  constructor(
    public readonly code: string,
    message: string,
    public readonly status: number = 0,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

interface ServerError {
  code?: unknown;
  message?: unknown;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, init);
  } catch {
    throw new ApiError('NETWORK', t('errors.network'));
  }
  if (!res.ok) {
    let body: ServerError = {};
    try {
      body = (await res.json()) as ServerError;
    } catch {
      // Non-JSON error (e.g. proxy page). Never show raw bodies to the user.
    }
    const code = typeof body.code === 'string' ? body.code : 'UNKNOWN';
    const message = typeof body.message === 'string' ? body.message : t('errors.unknown');
    throw new ApiError(code, message, res.status);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export type ResumeLanguage = 'he' | 'en' | 'mixed';

export interface ResumeInfo {
  id: string;
  file_kind: 'pdf' | 'docx';
  language: ResumeLanguage;
  char_count: number;
  created_at: string;
}

export const api = {
  uploadResume(file: File): Promise<ResumeInfo> {
    const form = new FormData();
    form.append('file', file);
    return request<ResumeInfo>('/resume', { method: 'POST', body: form });
  },
  getResume(): Promise<ResumeInfo> {
    return request<ResumeInfo>('/resume');
  },
};
