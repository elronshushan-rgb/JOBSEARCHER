import { useQuery } from '@tanstack/react-query';
import { t } from '../i18n';
import { api } from '../api/client';
import Alert from './Alert';

/** App-wide configuration problems, shown above every page. */
export default function StatusBanner() {
  const health = useQuery({ queryKey: ['health'], queryFn: api.health, retry: false, staleTime: 60_000 });
  if (!health.data) return null;
  if (!health.data.schema_ok) return <Alert kind="error">{t('status.schemaOutdated')}</Alert>;
  if (!health.data.llm_configured) return <Alert kind="info">{t('status.llmMissing')}</Alert>;
  return null;
}
