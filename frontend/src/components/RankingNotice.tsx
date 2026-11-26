import { t } from '../i18n';
import type { RankingState } from '../api/client';
import Alert from './Alert';

export default function RankingNotice({ state }: { state: RankingState | null }) {
  if (state === 'skipped') return <Alert kind="info">{t('results.rankingSkipped')}</Alert>;
  if (state === 'failed') return <Alert kind="error">{t('results.rankingFailed')}</Alert>;
  if (state === 'partial') return <Alert kind="info">{t('results.rankingPartial')}</Alert>;
  return null;
}
