import { useQuery } from '@tanstack/react-query';
import { t } from '../i18n';
import { api } from '../api/client';

export default function ProfilePage() {
  const resume = useQuery({ queryKey: ['resume'], queryFn: api.getResume, retry: false });
  return (
    <section className="card">
      <h2>{t('profile.heading')}</h2>
      <p className="muted">{resume.data ? t('profile.comingNext') : t('profile.empty')}</p>
    </section>
  );
}
