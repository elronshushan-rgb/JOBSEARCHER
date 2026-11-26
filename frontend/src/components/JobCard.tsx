import { t } from '../i18n';
import type { JobResult } from '../api/client';
import { formatDate, relativeDate } from '../utils/relativeDate';

export default function JobCard({ job, sourceName }: { job: JobResult; sourceName: string }) {
  return (
    <article className="job-card">
      <header className="job-card__header">
        <div>
          <h3 className="job-card__title" dir="auto">
            {job.title}
          </h3>
          <p className="job-card__meta">
            <bdi>{job.company}</bdi>
            {job.location && (
              <>
                {' · '}
                <bdi>{job.location}</bdi>
              </>
            )}
            {job.is_remote && <span className="badge badge--soft">{t('results.remote')}</span>}
          </p>
        </div>
        <span className="badge badge--source">
          {job.publisher && job.publisher !== sourceName
            ? t('results.sourceVia', { source: sourceName, publisher: job.publisher })
            : t('results.source', { source: sourceName })}
        </span>
      </header>
      <p className="muted small">
        {job.posted_date ? (
          <time dateTime={job.posted_date} title={formatDate(job.posted_date)}>
            {t('results.postedAt', { when: relativeDate(job.posted_date) })}
          </time>
        ) : (
          t('results.postedUnknown')
        )}
        {job.salary && (
          <>
            {' · '}
            <bdi>{job.salary}</bdi>
          </>
        )}
      </p>
      <a className="job-card__link" href={job.url} target="_blank" rel="noopener noreferrer">
        {t('results.openPosting')}
        <span className="visually-hidden"> {t('results.opensNewTab')}</span>
        <svg className="icon-dir" viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
          <path d="M9 6l6 6-6 6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
        </svg>
      </a>
    </article>
  );
}
