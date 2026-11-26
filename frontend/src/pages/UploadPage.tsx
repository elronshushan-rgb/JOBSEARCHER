import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { useLocation, useNavigate } from 'react-router-dom';
import { t } from '../i18n';
import { api, ApiError, type ResumeInfo } from '../api/client';
import Dropzone from '../components/Dropzone';
import Alert from '../components/Alert';
import Spinner from '../components/Spinner';

export default function UploadPage() {
  const navigate = useNavigate();
  const justDeleted = (useLocation().state as { deleted?: boolean } | null)?.deleted === true;
  const [clientError, setClientError] = useState<string | null>(null);
  const [uploaded, setUploaded] = useState<ResumeInfo | null>(null);

  const upload = useMutation({
    mutationFn: (file: File) => api.uploadResume(file),
    onSuccess: (info) => setUploaded(info),
  });

  const serverError =
    upload.error instanceof ApiError ? upload.error.message : upload.error ? t('errors.unknown') : null;
  const error = clientError ?? serverError;

  return (
    <section className="card stack">
      <h2>{t('upload.heading')}</h2>
      {justDeleted && !uploaded && <Alert kind="success">{t('data.deleted')}</Alert>}
      <p className="muted">{t('upload.intro')}</p>

      {uploaded ? (
        <>
          <Alert kind="success">
            <strong>{t('upload.successTitle')}</strong>
            <div>
              {t('upload.successDetails', {
                kind: uploaded.file_kind.toUpperCase(),
                language: t(`languages.${uploaded.language}`),
                chars: new Intl.NumberFormat('he-IL').format(uploaded.char_count),
              })}
            </div>
          </Alert>
          <div className="row">
            <button type="button" className="btn btn--primary" onClick={() => navigate('/profile')}>
              {t('upload.continue')}
            </button>
            <button
              type="button"
              className="btn"
              onClick={() => {
                setUploaded(null);
                upload.reset();
              }}
            >
              {t('upload.replace')}
            </button>
          </div>
        </>
      ) : (
        <>
          <Dropzone
            disabled={upload.isPending}
            onFile={(file) => {
              setClientError(null);
              upload.mutate(file);
            }}
            onReject={(msg) => {
              upload.reset();
              setClientError(msg);
            }}
          />
          {upload.isPending && <Spinner label={t('upload.uploading')} />}
          {error && <Alert kind="error">{error}</Alert>}
        </>
      )}
      <p className="muted small">{t('upload.privacy')}</p>
    </section>
  );
}
