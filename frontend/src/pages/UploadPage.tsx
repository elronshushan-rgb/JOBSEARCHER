import { t } from '../i18n';

export default function UploadPage() {
  return (
    <section className="card">
      <h2>{t('upload.heading')}</h2>
      <p className="muted">{t('app.tagline')}</p>
      <p>{t('upload.placeholder')}</p>
    </section>
  );
}
