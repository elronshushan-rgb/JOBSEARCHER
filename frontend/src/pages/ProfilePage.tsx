import { t } from '../i18n';

export default function ProfilePage() {
  return (
    <section className="card">
      <h2>{t('profile.heading')}</h2>
      <p className="muted">{t('profile.empty')}</p>
    </section>
  );
}
