import { t } from '../i18n';

export default function ResultsPage() {
  return (
    <section className="card">
      <h2>{t('results.heading')}</h2>
      <p className="muted">{t('results.empty')}</p>
    </section>
  );
}
