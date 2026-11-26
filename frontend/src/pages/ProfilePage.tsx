import { useEffect, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useNavigate } from 'react-router-dom';
import { t } from '../i18n';
import { api, ApiError, type CandidateProfile, type ProfileResponse } from '../api/client';
import ProfileForm from '../components/ProfileForm';
import Alert from '../components/Alert';
import Spinner from '../components/Spinner';

const errorMessage = (e: unknown) => (e instanceof ApiError ? e.message : t('errors.unknown'));

export default function ProfilePage() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const autoStarted = useRef(false);
  const [savedNotice, setSavedNotice] = useState(false);
  // Bumped on regenerate so the form re-initializes from the fresh profile.
  const [formKey, setFormKey] = useState(0);

  const profile = useQuery({ queryKey: ['profile'], queryFn: api.getProfile, retry: false });

  const generate = useMutation({
    mutationFn: api.generateProfile,
    onSuccess: (data) => {
      qc.setQueryData<ProfileResponse>(['profile'], data);
      setFormKey((k) => k + 1);
    },
  });

  const save = useMutation({
    mutationFn: (args: { profile: CandidateProfile; thenSearch: boolean }) => api.saveProfile(args.profile),
    onSuccess: (data, args) => {
      qc.setQueryData<ProfileResponse>(['profile'], data);
      if (args.thenSearch) navigate('/results', { state: { startSearch: true } });
      else setSavedNotice(true);
    },
  });

  const missingCode = profile.error instanceof ApiError ? profile.error.code : null;

  // First visit after upload: the resume exists but no profile yet, so generate it.
  useEffect(() => {
    if (missingCode === 'PROFILE_MISSING' && !autoStarted.current) {
      autoStarted.current = true;
      generate.mutate();
    }
  }, [missingCode, generate]);

  const regenerate = () => {
    if (profile.data?.edited && !window.confirm(t('profile.regenerateConfirm'))) return;
    setSavedNotice(false);
    generate.mutate();
  };

  let body: JSX.Element;
  if (generate.isPending) {
    body = <Spinner label={t('profile.generating')} />;
  } else if (generate.isError) {
    body = (
      <>
        <Alert kind="error">{errorMessage(generate.error)}</Alert>
        <button type="button" className="btn" onClick={() => generate.mutate()}>
          {t('profile.retry')}
        </button>
      </>
    );
  } else if (profile.data) {
    body = (
      <>
        <div className="row">
          {profile.data.edited && <span className="badge">{t('profile.editedBadge')}</span>}
          <button type="button" className="btn btn--link" onClick={regenerate}>
            {t('profile.regenerate')}
          </button>
        </div>
        {savedNotice && <Alert kind="success">{t('profile.saved')}</Alert>}
        {save.isError && <Alert kind="error">{errorMessage(save.error)}</Alert>}
        <ProfileForm
          key={formKey}
          initial={profile.data.profile}
          saving={save.isPending}
          onSave={(p, thenSearch) => {
            setSavedNotice(false);
            save.mutate({ profile: p, thenSearch });
          }}
        />
      </>
    );
  } else if (missingCode === 'RESUME_MISSING') {
    body = (
      <>
        <p className="muted">{t('profile.noResume')}</p>
        <Link className="btn btn--primary" to="/upload">
          {t('profile.goUpload')}
        </Link>
      </>
    );
  } else if (profile.isError && missingCode !== 'PROFILE_MISSING') {
    body = <Alert kind="error">{errorMessage(profile.error)}</Alert>;
  } else {
    body = <Spinner label={t('profile.loading')} />;
  }

  return (
    <section className="card stack">
      <h2>{t('profile.heading')}</h2>
      {profile.data && <p className="muted">{t('profile.intro')}</p>}
      {body}
    </section>
  );
}
