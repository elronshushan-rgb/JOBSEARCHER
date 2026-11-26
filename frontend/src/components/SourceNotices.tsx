import { t } from '../i18n';
import type { SourceRunInfo } from '../api/client';
import Alert from './Alert';

interface Notice {
  key: string;
  kind: 'error' | 'info';
  text: string;
}

function noticeFor(s: SourceRunInfo): Notice | null {
  const source = s.display_name;
  switch (s.status) {
    case 'failed':
      return { key: s.source, kind: 'error', text: t('results.sourceFailed', { source }) };
    case 'partial':
      return { key: s.source, kind: 'info', text: t('results.sourcePartial', { source }) };
    case 'not_configured':
      return { key: s.source, kind: 'info', text: t('results.sourceNotConfigured', { source }) };
    default:
      return null;
  }
}

export default function SourceNotices({ sources }: { sources: SourceRunInfo[] }) {
  const notices = sources.map(noticeFor).filter((n): n is Notice => n !== null);
  if (notices.length === 0) return null;
  return (
    <div className="stack-sm">
      {notices.map((n) => (
        <Alert key={n.key} kind={n.kind}>
          {n.text}
        </Alert>
      ))}
    </div>
  );
}
