import { fireEvent, screen, within } from '@testing-library/react';
import ResultsPage from '../pages/ResultsPage';
import type { JobResult, SearchResponse } from '../api/client';
import { t } from '../i18n';
import { renderWithProviders } from '../test-utils';
import { relativeDate } from '../utils/relativeDate';

const jsonRes = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

const job: JobResult = {
  id: 'r1', job_id: 'j1', fingerprint: 'f', title: 'Senior Backend Engineer', company: 'Acme',
  location: 'Tel Aviv', description: '', url: 'https://jobs.example/1', source: 'jsearch',
  posted_date: new Date(Date.now() - 3 * 86400_000).toISOString(), salary: null, is_remote: true,
  employment_type: null, publisher: 'LinkedIn', also_on: [], prefilter_score: 0.5, score: null, reasons: [], gaps: [], unsuitable: false, unsuitable_reason: null, mark: null,
};

const search = (over: Partial<SearchResponse> = {}): SearchResponse => ({
  id: 's1', status: 'done', error_code: null, created_at: '', finished_at: '', ranking_status: 'ok', ranking_error: null, total_found: 1, cleanup: {},
  sources: [
    { source: 'jsearch', display_name: 'JSearch', status: 'ok', job_count: 1, cached_calls: 0, failed_calls: 0 },
    { source: 'adzuna', display_name: 'Adzuna', status: 'failed', job_count: 0, cached_calls: 0, failed_calls: 2 },
  ],
  search_links: [
    { site: 'linkedin', site_name: 'LinkedIn', label: 'Backend Engineer', url: 'https://www.linkedin.com/jobs/search/?keywords=Backend+Engineer' },
    { site: 'drushim', site_name: 'Drushim', label: 'מפתח Backend', url: 'https://www.drushim.co.il/jobs/?searchterm=x' },
  ],
  jobs: [job],
  ...over,
});

function mockFetch(handler: (url: string, init?: RequestInit) => Response) {
  const m = vi.fn(async (url: string, init?: RequestInit) => handler(url, init));
  vi.stubGlobal('fetch', m);
  return m;
}

afterEach(() => vi.unstubAllGlobals());

describe('ResultsPage', () => {
  it('shows latest results with Hebrew source-failure notice and search links', async () => {
    mockFetch((url) => (url === '/api/search/latest' || url === '/api/search/s1' ? jsonRes(search()) : jsonRes({}, 500)));
    renderWithProviders(<ResultsPage />);

    const card = (await screen.findByRole('heading', { name: 'Senior Backend Engineer' })).closest('article')!;
    expect(screen.getByRole('heading', { name: 'Senior Backend Engineer' })).toHaveAttribute('dir', 'auto');
    expect(within(card).getByText(t('results.sourceVia', { source: 'JSearch', publisher: 'LinkedIn' }))).toBeInTheDocument();
    expect(within(card).getByText(/לפני 3 ימים/)).toBeInTheDocument();
    const link = within(card).getByRole('link', { name: new RegExp(t('results.openPosting')) });
    expect(link).toHaveAttribute('href', 'https://jobs.example/1');
    expect(link).toHaveAttribute('rel', 'noopener noreferrer');

    expect(screen.getByRole('alert')).toHaveTextContent(t('results.sourceFailed', { source: 'Adzuna' }));
    expect(screen.getByText(t('results.searchLinksHeading'))).toBeInTheDocument();
    expect(screen.getByText(t('results.searchLinksSite', { site: 'Drushim' }))).toBeInTheDocument();
    const drushim = screen.getByRole('link', { name: /מפתח Backend/ });
    expect(drushim).toHaveAttribute('href', 'https://www.drushim.co.il/jobs/?searchterm=x');
    expect(drushim).toHaveAttribute('target', '_blank');
  });

  it('starts a search and polls until done', async () => {
    let polls = 0;
    const fetchMock = mockFetch((url, init) => {
      if (url === '/api/search/latest') return jsonRes({ code: 'SEARCH_MISSING', message: 'x' }, 404);
      if (url === '/api/search' && init?.method === 'POST') return jsonRes(search({ status: 'pending', jobs: [] }), 202);
      if (url === '/api/search/s1') {
        polls += 1;
        return jsonRes(polls < 2 ? search({ status: 'running', jobs: [] }) : search());
      }
      return jsonRes({}, 500);
    });
    renderWithProviders(<ResultsPage />);
    expect(await screen.findByText(t('results.noSearch'))).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: t('results.startSearch') }));
    expect(await screen.findByText(t('results.searching'))).toBeInTheDocument();
    expect(await screen.findByRole('heading', { name: 'Senior Backend Engineer' }, { timeout: 5000 })).toBeInTheDocument();
    expect(polls).toBeGreaterThanOrEqual(2);
    expect(fetchMock).toHaveBeenCalledWith('/api/search', expect.objectContaining({ method: 'POST' }));
  });

  it('auto-starts when navigated with startSearch state', async () => {
    const fetchMock = mockFetch((url, init) => {
      if (url === '/api/search' && init?.method === 'POST') return jsonRes(search(), 202);
      if (url === '/api/search/s1') return jsonRes(search());
      return jsonRes(search());
    });
    renderWithProviders(<ResultsPage />, { route: { pathname: '/results', state: { startSearch: true } } });
    expect(await screen.findByRole('heading', { name: 'Senior Backend Engineer' })).toBeInTheDocument();
    expect(fetchMock.mock.calls.filter(([, i]) => (i as RequestInit | undefined)?.method === 'POST')).toHaveLength(1);
  });

  it('sends users without a profile to the profile page', async () => {
    mockFetch(() => jsonRes({ code: 'PROFILE_MISSING', message: 'x' }, 404));
    renderWithProviders(<ResultsPage />);
    expect(await screen.findByText(t('results.noProfile'))).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: t('results.startSearch') })).not.toBeInTheDocument();
  });

  it('explains when no sources are enabled', async () => {
    mockFetch(() => jsonRes(search({ sources: [], jobs: [] })));
    renderWithProviders(<ResultsPage />);
    expect(await screen.findByText(t('results.noSourcesEnabled'))).toBeInTheDocument();
  });
});

describe('relativeDate', () => {
  const now = new Date('2026-11-26T12:00:00Z');
  it('formats in Hebrew', () => {
    expect(relativeDate('2026-11-23T12:00:00Z', now)).toBe('לפני 3 ימים');
    expect(relativeDate('2026-11-25T12:00:00Z', now)).toBe('אתמול');
    expect(relativeDate('2026-11-26T11:59:30Z', now)).toBe('עכשיו');
  });
});
