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

const json = (body: unknown): RequestInit => ({
  method: 'PUT',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
});

export const api = {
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
  saveProfile(profile: CandidateProfile): Promise<ProfileResponse> {
    return request<ProfileResponse>('/profile', json(profile));
  },
};
