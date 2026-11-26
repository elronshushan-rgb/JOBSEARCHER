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

export type Seniority = 'junior' | 'mid' | 'senior' | 'lead';
export type WorkMode = 'remote' | 'hybrid' | 'onsite';
export type JobScope = 'full_time' | 'part_time' | 'any';

export const SENIORITIES: readonly Seniority[] = ['junior', 'mid', 'senior', 'lead'];
export const WORK_MODES: readonly WorkMode[] = ['remote', 'hybrid', 'onsite'];
export const JOB_SCOPES: readonly JobScope[] = ['full_time', 'part_time', 'any'];

export interface RoleTitle {
  title_he: string;
  title_en: string;
}

export interface CandidateProfile {
  summary_he: string;
  roles: RoleTitle[];
  seniority: Seniority;
  years_experience: number | null;
  technical_skills: string[];
  soft_skills: string[];
  domains: string[];
  education: { degree: string; institution: string | null; year: string | null }[];
  certifications: string[];
  languages: { language: string; level: string | null }[];
  preferred_location: string | null;
  preferences: { locations: string[]; work_modes: WorkMode[]; job_scope: JobScope };
}

export interface ProfileResponse {
  profile: CandidateProfile;
  edited: boolean;
  updated_at: string;
}

export type SearchStatus = 'pending' | 'running' | 'ranking' | 'done' | 'failed';
export type JobMark = 'saved' | 'not_relevant';
export type RankingState = 'ok' | 'partial' | 'failed' | 'skipped';
export type SourceState = 'ok' | 'partial' | 'failed' | 'not_configured';

export interface SourceRunInfo {
  source: string;
  display_name: string;
  status: SourceState;
  job_count: number;
  cached_calls: number;
  failed_calls: number;
}

export interface JobResult {
  id: string;
  job_id: string;
  fingerprint: string;
  title: string;
  company: string;
  location: string;
  description: string;
  url: string;
  source: string;
  posted_date: string | null;
  salary: string | null;
  is_remote: boolean | null;
  employment_type: string | null;
  publisher: string | null;
  also_on: { source: string; url: string; publisher: string | null }[];
  prefilter_score: number | null;
  score: number | null;
  reasons: string[];
  gaps: string[];
  unsuitable: boolean;
  unsuitable_reason: string | null;
  mark: JobMark | null;
}

export interface SearchResponse {
  id: string;
  status: SearchStatus;
  error_code: string | null;
  created_at: string;
  finished_at: string | null;
  ranking_status: RankingState | null;
  ranking_error: string | null;
  total_found: number;
  cleanup: Partial<Record<'fetched' | 'duplicates' | 'stale' | 'work_mode' | 'job_scope', number>>;
  sources: SourceRunInfo[];
  search_links: { site: string; site_name: string; label: string; url: string }[];
  jobs: JobResult[];
}

const json = (body: unknown): RequestInit => ({
  method: 'PUT',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
});

export interface Health {
  status: string;
  llm_configured: boolean;
  schema_ok: boolean;
}

export interface ExportFilters {
  source: string;
  location: string;
  minScore: number;
  maxAgeDays: number;
  savedOnly: boolean;
  showNotRelevant: boolean;
}

/** CSV download URL for a search, with the same filters the results screen applies. */
export function exportCsvUrl(searchId: string, f: ExportFilters): string {
  const q = new URLSearchParams();
  if (f.source) q.set('source', f.source);
  if (f.location) q.set('location', f.location);
  if (f.minScore) q.set('min_score', String(f.minScore));
  if (f.maxAgeDays) q.set('max_age_days', String(f.maxAgeDays));
  if (f.savedOnly) q.set('saved_only', 'true');
  if (f.showNotRelevant) q.set('include_not_relevant', 'true');
  const qs = q.toString();
  return `/api/search/${encodeURIComponent(searchId)}/export.csv${qs ? `?${qs}` : ''}`;
}

export const api = {
  health(): Promise<Health> {
    return request<Health>('/health');
  },
  deleteAllData(): Promise<void> {
    return request<void>('/data', { method: 'DELETE' });
  },
  uploadResume(file: File): Promise<ResumeInfo> {
    const form = new FormData();
    form.append('file', file);
    return request<ResumeInfo>('/resume', { method: 'POST', body: form });
  },
  getResume(): Promise<ResumeInfo> {
    return request<ResumeInfo>('/resume');
  },
  getProfile(): Promise<ProfileResponse> {
    return request<ProfileResponse>('/profile');
  },
  generateProfile(): Promise<ProfileResponse> {
    return request<ProfileResponse>('/profile/generate', { method: 'POST' });
  },
  startSearch(): Promise<SearchResponse> {
    return request<SearchResponse>('/search', { method: 'POST' });
  },
  getSearch(id: string): Promise<SearchResponse> {
    return request<SearchResponse>(`/search/${encodeURIComponent(id)}`);
  },
  getLatestSearch(): Promise<SearchResponse> {
    return request<SearchResponse>('/search/latest');
  },
  setMark(fingerprint: string, status: JobMark | null): Promise<unknown> {
    return request(`/jobs/${encodeURIComponent(fingerprint)}/mark`, json({ status }));
  },
  saveProfile(profile: CandidateProfile): Promise<ProfileResponse> {
    return request<ProfileResponse>('/profile', json(profile));
  },
};
