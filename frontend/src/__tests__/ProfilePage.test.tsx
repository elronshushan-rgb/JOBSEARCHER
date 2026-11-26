import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import ProfilePage from '../pages/ProfilePage';
import type { CandidateProfile } from '../api/client';
import { t } from '../i18n';
import { renderWithProviders } from '../test-utils';

const PROFILE: CandidateProfile = {
  summary_he: 'מפתחת Full Stack בכירה.',
  roles: [
    { title_he: 'מפתח/ת Full Stack', title_en: 'Full Stack Developer' },
    { title_he: 'מפתח/ת Backend', title_en: 'Backend Engineer' },
    { title_he: 'ראש/ת צוות', title_en: 'Team Lead' },
  ],
  seniority: 'senior',
  years_experience: 7,
  technical_skills: ['Python', 'React'],
  soft_skills: ['הובלת צוות'],
  domains: ['פינטק'],
  education: [{ degree: 'תואר ראשון במדעי המחשב', institution: 'אוניברסיטת חיפה', year: null }],
  certifications: [],
  languages: [{ language: 'עברית', level: 'שפת אם' }],
  preferred_location: 'תל אביב',
  preferences: { locations: ['תל אביב'], work_modes: ['remote', 'hybrid', 'onsite'], job_scope: 'full_time' },
};

const jsonRes = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

type Handler = (init?: RequestInit) => Response;

function mockApi(routes: Record<string, Handler>) {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const key = `${init?.method ?? 'GET'} ${url}`;
    const h = routes[key];
    if (!h) throw new Error(`unexpected ${key}`);
    return h(init);
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

describe('ProfilePage', () => {
  it('auto-generates the profile when none exists yet', async () => {
    const fetchMock = mockApi({
      'GET /api/profile': () => jsonRes({ code: 'PROFILE_MISSING', message: 'אין פרופיל' }, 404),
      'POST /api/profile/generate': () => jsonRes({ profile: PROFILE, edited: false, updated_at: '' }),
    });
    renderWithProviders(<ProfilePage />);
    expect(await screen.findByDisplayValue('Full Stack Developer')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith('/api/profile/generate', expect.objectContaining({ method: 'POST' }));
    expect(fetchMock.mock.calls.filter(([u]) => u === '/api/profile/generate')).toHaveLength(1);
  });

  it('asks to upload when there is no resume', async () => {
    mockApi({ 'GET /api/profile': () => jsonRes({ code: 'RESUME_MISSING', message: 'x' }, 404) });
    renderWithProviders(<ProfilePage />);
    expect(await screen.findByText(t('profile.noResume'))).toBeInTheDocument();
    expect(screen.getByRole('link', { name: t('profile.goUpload') })).toHaveAttribute('href', '/upload');
  });

  it('shows a Hebrew error with retry when generation fails', async () => {
    mockApi({
      'GET /api/profile': () => jsonRes({ code: 'PROFILE_MISSING', message: 'x' }, 404),
      'POST /api/profile/generate': () => jsonRes({ code: 'LLM_BUSY', message: 'שירות הניתוח עמוס כרגע.' }, 503),
    });
    renderWithProviders(<ProfilePage />);
    expect(await screen.findByRole('alert')).toHaveTextContent('שירות הניתוח עמוס כרגע.');
    expect(screen.getByRole('button', { name: t('profile.retry') })).toBeInTheDocument();
  });

  it('edits skills, roles and preferences, then saves them', async () => {
    let saved: CandidateProfile | null = null;
    mockApi({
      'GET /api/profile': () => jsonRes({ profile: PROFILE, edited: false, updated_at: '' }),
      'PUT /api/profile': (init) => {
        saved = JSON.parse(String(init?.body)) as CandidateProfile;
        return jsonRes({ profile: saved, edited: true, updated_at: '' });
      },
    });
    renderWithProviders(<ProfilePage />);
    await screen.findByDisplayValue('Full Stack Developer');

    // Add a technical skill (duplicate in different case is ignored).
    const skillInput = screen.getByLabelText(t('tags.inputLabel', { label: t('profile.technicalSkills') }));
    fireEvent.change(skillInput, { target: { value: 'Kubernetes' } });
    fireEvent.keyDown(skillInput, { key: 'Enter' });
    fireEvent.change(skillInput, { target: { value: 'react' } });
    fireEvent.keyDown(skillInput, { key: 'Enter' });
    // Remove a skill.
    fireEvent.click(screen.getByRole('button', { name: t('tags.remove', { value: 'Python' }) }));
    // Remove a role.
    fireEvent.click(screen.getByRole('button', { name: t('profile.removeRole', { title: 'ראש/ת צוות' }) }));
    // Preferences: only remote, any scope.
    fireEvent.click(screen.getByLabelText(t('workMode.hybrid')));
    fireEvent.click(screen.getByLabelText(t('workMode.onsite')));
    fireEvent.click(screen.getByLabelText(t('jobScope.any')));

    fireEvent.click(screen.getByRole('button', { name: t('profile.save') }));
    expect(await screen.findByText(t('profile.saved'))).toBeInTheDocument();
    expect(saved).not.toBeNull();
    const s = saved as unknown as CandidateProfile;
    expect(s.technical_skills).toEqual(['React', 'Kubernetes']);
    expect(s.roles.map((r) => r.title_en)).toEqual(['Full Stack Developer', 'Backend Engineer']);
    expect(s.preferences.work_modes).toEqual(['remote']);
    expect(s.preferences.job_scope).toBe('any');
  });

  it('blocks saving with no work mode or with incomplete roles', async () => {
    const fetchMock = mockApi({
      'GET /api/profile': () => jsonRes({ profile: PROFILE, edited: false, updated_at: '' }),
    });
    renderWithProviders(<ProfilePage />);
    await screen.findByDisplayValue('Full Stack Developer');

    for (const m of ['remote', 'hybrid', 'onsite'] as const) fireEvent.click(screen.getByLabelText(t(`workMode.${m}`)));
    fireEvent.click(screen.getByRole('button', { name: t('profile.save') }));
    expect(await screen.findByRole('alert')).toHaveTextContent(t('profile.errorNoWorkMode'));

    fireEvent.click(screen.getByLabelText(t('workMode.remote')));
    fireEvent.click(screen.getByRole('button', { name: t('profile.addRole') }));
    const heInputs = screen.getAllByLabelText(t('profile.roleHe'));
    fireEvent.change(heInputs[heInputs.length - 1]!, { target: { value: 'תפקיד בלי שם באנגלית' } });
    fireEvent.click(screen.getByRole('button', { name: t('profile.save') }));
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent(t('profile.errorNoRoles')));

    expect(fetchMock.mock.calls.some(([, init]) => (init as RequestInit | undefined)?.method === 'PUT')).toBe(false);
  });

  it('renders mixed Hebrew/English values isolated with bdi', async () => {
    mockApi({ 'GET /api/profile': () => jsonRes({ profile: PROFILE, edited: false, updated_at: '' }) });
    renderWithProviders(<ProfilePage />);
    const list = await screen.findByRole('list', { name: t('profile.technicalSkills') });
    expect(within(list).getByText('React').tagName).toBe('BDI');
  });
});
