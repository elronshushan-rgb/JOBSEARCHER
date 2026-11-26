import type { JobResult } from '../api/client';

export interface ResultFilters {
  source: string; // '' = all
  location: string; // '' = all
  minScore: number; // 0 = no minimum
  maxAgeDays: number; // 0 = any time
  savedOnly: boolean;
  showNotRelevant: boolean;
}

export const DEFAULT_FILTERS: ResultFilters = {
  source: '',
  location: '',
  minScore: 0,
  maxAgeDays: 0,
  savedOnly: false,
  showNotRelevant: false,
};

export const AGE_OPTIONS = [3, 7, 14, 30] as const;

/** Pure filter used by the results page (unit-tested). */
export function applyFilters(jobs: JobResult[], f: ResultFilters, now: Date = new Date()): JobResult[] {
  const cutoff = f.maxAgeDays ? now.getTime() - f.maxAgeDays * 86_400_000 : null;
  return jobs.filter((j) => {
    if (!f.showNotRelevant && j.mark === 'not_relevant') return false;
    if (f.savedOnly && j.mark !== 'saved') return false;
    if (f.source && j.source !== f.source) return false;
    if (f.location && j.location !== f.location) return false;
    if (f.minScore > 0 && (j.score === null || j.score < f.minScore)) return false;
    if (cutoff !== null && (!j.posted_date || new Date(j.posted_date).getTime() < cutoff)) return false;
    return true;
  });
}

export const isDefault = (f: ResultFilters) =>
  (Object.keys(DEFAULT_FILTERS) as (keyof ResultFilters)[]).every((k) => f[k] === DEFAULT_FILTERS[k]);
