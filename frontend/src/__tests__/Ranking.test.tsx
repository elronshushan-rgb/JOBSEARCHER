import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import ResultsPage from '../pages/ResultsPage';
import type { JobResult, SearchResponse } from '../api/client';
import { t } from '../i18n';
import { renderWithProviders } from '../test-utils';
import { applyFilters, DEFAULT_FILTERS } from '../utils/filters';

const NOW = Date.now();
const iso = (daysAgo: number) => new Date(NOW - daysAgo * 86_400_000).toISOString();

const mk = (over: Partial<JobResult>): JobResult => ({
  id: over.fingerprint ?? 'x', job_id: 'j', fingerprint: 'x', title: 'Job', company: 'Co', location: 'Tel Aviv',
  description: '', url: 'https://x.test', source: 'jsearch', posted_date: iso(2), salary: null, is_remote: null,
  employment_type: null, publisher: null, also_on: [], prefilter_score: 0.5, score: 70, reasons: [], gaps: [], unsuitable: false,
  unsuitable_reason: null, mark: null, ...over,
});

const JOBS: JobResult[] = [
  mk({ fingerprint: 'a', title: 'Senior Full Stack Engineer', score: 91, also_on: [{ source: 'adzuna', url: 'https://z.test/a', publisher: null }], reasons: ['ניסיון של 7 שנים ב-Python ו-React'], gaps: ['Kubernetes'] }),
  mk({ fingerprint: 'b', title: 'Backend Developer', score: 64, location: 'Haifa', source: 'adzuna', posted_date: iso(20) }),
  mk({ fingerprint: 'c', title: 'VP Engineering', score: 25, unsuitable: true, unsuitable_reason: 'דורש ניסיון ניהולי בכיר' }),
  mk({ fingerprint: 'd', title: 'Hidden job', score: 80, mark: 'not_relevant' }),
];

const search = (over: Partial<SearchResponse> = {}): SearchResponse => ({
  id: 's1', status: 'done', error_code: null, created_at: '', finished_at: '', ranking_status: 'ok', ranking_error: null,
  total_found: 57, cleanup: { duplicates: 3, stale: 4, work_mode: 1 },
  sources: [
    { source: 'jsearch', display_name: 'JSearch', status: 'ok', job_count: 3, cached_calls: 0, failed_calls: 0 },
    { source: 'adzuna', display_name: 'Adzuna', status: 'ok', job_count: 1, cached_calls: 0, failed_calls: 0 },
  ],
  search_links: [], jobs: JOBS, ...over,
});

const jsonRes = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), { status, headers: { 'Content-Type': 'application/json' } });

function setup(over: Partial<SearchResponse> = {}, markStatus = 200) {
  const calls: { url: string; body: unknown }[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method === 'PUT') {
      calls.push({ url, body: JSON.parse(String(init.body)) });
      return jsonRes(markStatus === 200 ? {} : { code: 'INTERNAL', message: 'x' }, markStatus);
    }
    return jsonRes(search(over));
  }));
  renderWithProviders(<ResultsPage />);
  return calls;
}

const card = async (title: string) => (await screen.findByRole('heading', { name: title })).closest('article')!;

afterEach(() => vi.unstubAllGlobals());

describe('ranked results', () => {
  it('shows score, Hebrew reasons and gaps, and hides not-relevant jobs by default', async () => {
    setup();
    const top = await card('Senior Full Stack Engineer');
    expect(within(top).getByLabelText(t('results.scoreLabel', { score: 91 }))).toHaveTextContent('91');
    expect(within(top).getByText(t('results.reasonsHeading'))).toBeInTheDocument();
    expect(within(top).getByText('ניסיון של 7 שנים ב-Python ו-React')).toBeInTheDocument();
    expect(within(top).getByText('Kubernetes')).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Hidden job' })).not.toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('מוצגות 3 מתוך 4 המשרות המובילות (נמצאו 57 משרות בסך הכול)');
  });

  it('shows where else a posting was found and the cleanup summary', async () => {
    setup();
    const top = await card('Senior Full Stack Engineer');
    expect(within(top).getByText(t('results.alsoOn'), { exact: false })).toBeInTheDocument();
    expect(within(top).getByRole('link', { name: /Adzuna/ })).toHaveAttribute('href', 'https://z.test/a');
    expect(screen.getByText(t('results.cleanupSummary', { duplicates: 3, filtered: 5 }))).toBeInTheDocument();
  });

  it('flags unsuitable jobs with the reason', async () => {
    setup();
    const vp = await card('VP Engineering');
    expect(within(vp).getByRole('note')).toHaveTextContent(`${t('results.unsuitable')}: דורש ניסיון ניהולי בכיר`);
  });

  it('saves and marks not relevant, persisting via the API', async () => {
    const calls = setup();
    const top = await card('Senior Full Stack Engineer');
    const save = within(top).getByRole('button', { name: `☆ ${t('results.save')}` });
    fireEvent.click(save);
    expect(await within(top).findByRole('button', { name: `★ ${t('results.saved')}` })).toHaveAttribute('aria-pressed', 'true');
    expect(calls[0]).toEqual({ url: '/api/jobs/a/mark', body: { status: 'saved' } });

    fireEvent.click(within(await card('Backend Developer')).getByRole('button', { name: t('results.notRelevant') }));
    await waitFor(() => expect(calls[1]).toEqual({ url: '/api/jobs/b/mark', body: { status: 'not_relevant' } }));
    await screen.findByText('מוצגות 2 מתוך 4 המשרות המובילות (נמצאו 57 משרות בסך הכול)');
  });

  it('offers a CSV export link that follows the filters', async () => {
    setup();
    await card('Senior Full Stack Engineer');
    const link = screen.getByRole('link', { name: t('results.exportCsv') });
    expect(link).toHaveAttribute('href', '/api/search/s1/export.csv');
    fireEvent.change(screen.getByLabelText(t('filters.source')), { target: { value: 'adzuna' } });
    expect(link).toHaveAttribute('href', '/api/search/s1/export.csv?source=adzuna');
  });

  it('shows a Hebrew error if saving a mark fails', async () => {
    setup({}, 500);
    fireEvent.click(within(await card('Senior Full Stack Engineer')).getByRole('button', { name: `☆ ${t('results.save')}` }));
    expect(await screen.findByText(t('results.markError'))).toBeInTheDocument();
  });

  it('filters by source, min score and date via the filter bar', async () => {
    setup();
    await card('Senior Full Stack Engineer');
    fireEvent.change(screen.getByLabelText(t('filters.source')), { target: { value: 'adzuna' } });
    expect(screen.queryByRole('heading', { name: 'Senior Full Stack Engineer' })).not.toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Backend Developer' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: t('results.clearFilters') }));
    fireEvent.change(screen.getByLabelText(t('filters.minScore', { score: 0 })), { target: { value: '70' } });
    expect(screen.queryByRole('heading', { name: 'Backend Developer' })).not.toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Senior Full Stack Engineer' })).toBeInTheDocument();
  });

  it.each([
    ['skipped', 'results.rankingSkipped'],
    ['failed', 'results.rankingFailed'],
    ['partial', 'results.rankingPartial'],
  ] as const)('shows the %s ranking notice', async (state, key) => {
    setup({ ranking_status: state });
    expect(await screen.findByText(t(key))).toBeInTheDocument();
  });

  it('hides the score filter when nothing was scored', async () => {
    setup({ ranking_status: 'skipped', jobs: JOBS.map((j) => ({ ...j, score: null })) });
    await card('Senior Full Stack Engineer');
    expect(screen.queryByLabelText(/ציון מינימלי/)).not.toBeInTheDocument();
  });
});

describe('applyFilters', () => {
  const now = new Date(NOW);
  it('applies every filter', () => {
    const f = DEFAULT_FILTERS;
    expect(applyFilters(JOBS, f, now).map((j) => j.fingerprint)).toEqual(['a', 'b', 'c']);
    expect(applyFilters(JOBS, { ...f, showNotRelevant: true }, now)).toHaveLength(4);
    expect(applyFilters(JOBS, { ...f, location: 'Haifa' }, now).map((j) => j.fingerprint)).toEqual(['b']);
    expect(applyFilters(JOBS, { ...f, maxAgeDays: 7 }, now).map((j) => j.fingerprint)).toEqual(['a', 'c']);
    expect(applyFilters(JOBS, { ...f, minScore: 60 }, now).map((j) => j.fingerprint)).toEqual(['a', 'b']);
    expect(applyFilters([mk({ score: null })], { ...f, minScore: 10 }, now)).toEqual([]);
    expect(applyFilters([mk({ posted_date: null })], { ...f, maxAgeDays: 30 }, now)).toEqual([]);
    expect(applyFilters([...JOBS, mk({ fingerprint: 's', mark: 'saved' })], { ...f, savedOnly: true }, now).map((j) => j.fingerprint)).toEqual(['s']);
  });
});
