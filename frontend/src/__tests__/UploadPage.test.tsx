import { fireEvent, screen } from '@testing-library/react';
import UploadPage from '../pages/UploadPage';
import { t } from '../i18n';
import { renderWithProviders } from '../test-utils';

const renderPage = () => renderWithProviders(<UploadPage />);

function choose(file: File) {
  fireEvent.change(screen.getByTestId('resume-input'), { target: { files: [file] } });
}

const pdf = () => new File(['%PDF-1.4 fake'], 'cv.pdf', { type: 'application/pdf' });

afterEach(() => vi.unstubAllGlobals());

describe('UploadPage', () => {
  it('shows Hebrew drop zone text', () => {
    renderPage();
    expect(screen.getByText(t('upload.dropHere'))).toBeInTheDocument();
    expect(screen.getByRole('button', { name: t('upload.chooseFile') })).toBeInTheDocument();
  });

  it('rejects unsupported file types client-side with a Hebrew message', async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
    renderPage();
    choose(new File(['hello'], 'cv.txt', { type: 'text/plain' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(t('upload.errorBadType'));
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('shows success details after upload', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({ id: 'x', file_kind: 'pdf', language: 'he', char_count: 1234, created_at: '' }),
          { status: 201, headers: { 'Content-Type': 'application/json' } },
        ),
      ),
    );
    renderPage();
    choose(pdf());
    const status = await screen.findByRole('status');
    expect(status).toHaveTextContent(t('upload.successTitle'));
    expect(status).toHaveTextContent(`שפה: ${t('languages.he')}`);
    expect(status).toHaveTextContent('1,234');
    expect(screen.getByRole('button', { name: t('upload.continue') })).toBeInTheDocument();
  });

  it('shows the Hebrew server error and never a raw body', async () => {
    const serverMsg = 'לא הצלחנו לחלץ טקסט מהקובץ.';
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ code: 'RESUME_NO_TEXT', message: serverMsg }), { status: 422 }),
      ),
    );
    renderPage();
    choose(pdf());
    expect(await screen.findByRole('alert')).toHaveTextContent(serverMsg);
  });

  it('maps network failure to a Hebrew message', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
    renderPage();
    choose(pdf());
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent(t('errors.network'));
    expect(alert).not.toHaveTextContent('Failed to fetch');
  });
});
