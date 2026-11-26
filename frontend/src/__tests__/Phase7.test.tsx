import { fireEvent, screen, waitFor } from '@testing-library/react';
import App from '../App';
import ErrorBoundary from '../components/ErrorBoundary';
import { exportCsvUrl } from '../api/client';
import { t } from '../i18n';
import { renderWithProviders } from '../test-utils';
import { DEFAULT_FILTERS } from '../utils/filters';

const jsonRes = (b: unknown, status = 200) =>
  new Response(status === 204 ? null : JSON.stringify(b), { status, headers: { 'Content-Type': 'application/json' } });

function mockApi(health: { llm_configured: boolean; schema_ok: boolean }, deleteStatus = 204) {
  const calls: string[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    calls.push(`${init?.method ?? 'GET'} ${url}`);
    if (url === '/api/health') return jsonRes({ status: 'ok', ...health });
    if (url === '/api/data') return deleteStatus === 204 ? jsonRes(null, 204) : jsonRes({ code: 'INTERNAL', message: 'אירעה שגיאה' }, 500);
    return jsonRes({ code: 'RESUME_MISSING', message: 'x' }, 404);
  }));
  return calls;
}

afterEach(() => vi.unstubAllGlobals());

describe('delete all data', () => {
  it('asks for confirmation, can be cancelled with Escape, then deletes', async () => {
    const calls = mockApi({ llm_configured: true, schema_ok: true });
    renderWithProviders(<App />, { route: '/profile' });

    fireEvent.click(screen.getByRole('button', { name: t('data.deleteAll') }));
    const dialog = screen.getByRole('alertdialog', { name: t('data.confirmTitle') });
    expect(dialog).toHaveTextContent(t('data.confirmBody'));
    expect(screen.getByRole('button', { name: t('data.cancel') })).toHaveFocus();
    fireEvent.keyDown(dialog, { key: 'Escape' });
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    expect(calls).not.toContain('DELETE /api/data');

    fireEvent.click(screen.getByRole('button', { name: t('data.deleteAll') }));
    fireEvent.click(screen.getByRole('button', { name: t('data.confirm') }));
    expect(await screen.findByText(t('data.deleted'))).toBeInTheDocument(); // landed on upload page
    expect(calls).toContain('DELETE /api/data');
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
  });

  it('shows a Hebrew error inside the dialog if deletion fails', async () => {
    mockApi({ llm_configured: true, schema_ok: true }, 500);
    renderWithProviders(<App />, { route: '/upload' });
    fireEvent.click(screen.getByRole('button', { name: t('data.deleteAll') }));
    fireEvent.click(screen.getByRole('button', { name: t('data.confirm') }));
    const dialog = screen.getByRole('alertdialog');
    await waitFor(() => expect(dialog).toHaveTextContent('אירעה שגיאה'));
  });
});

describe('status banner', () => {
  it('explains when Claude is not configured', async () => {
    mockApi({ llm_configured: false, schema_ok: true });
    renderWithProviders(<App />, { route: '/upload' });
    expect(await screen.findByText(t('status.llmMissing'))).toBeInTheDocument();
  });

  it('explains an outdated local database', async () => {
    mockApi({ llm_configured: true, schema_ok: false });
    renderWithProviders(<App />, { route: '/upload' });
    expect(await screen.findByText(t('status.schemaOutdated'))).toBeInTheDocument();
  });
});

describe('CSV export URL', () => {
  it('carries the current filters', () => {
    expect(exportCsvUrl('s1', DEFAULT_FILTERS)).toBe('/api/search/s1/export.csv');
    expect(exportCsvUrl('s1', { ...DEFAULT_FILTERS, source: 'jsearch', minScore: 70, maxAgeDays: 7, savedOnly: true, showNotRelevant: true }))
      .toBe('/api/search/s1/export.csv?source=jsearch&min_score=70&max_age_days=7&saved_only=true&include_not_relevant=true');
  });
});

describe('error boundary', () => {
  it('shows a Hebrew message and no technical details', () => {
    const spy = vi.spyOn(console, 'error').mockImplementation(() => {});
    const Boom = () => {
      throw new Error('TypeError: secret stack detail');
    };
    renderWithProviders(
      <ErrorBoundary>
        <Boom />
      </ErrorBoundary>,
    );
    const alert = screen.getByRole('alert');
    expect(alert).toHaveTextContent(t('errors.crashTitle'));
    expect(alert).not.toHaveTextContent('secret stack detail');
    spy.mockRestore();
  });
});
