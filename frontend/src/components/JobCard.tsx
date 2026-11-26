import { t } from '../i18n';
import type { JobMark, JobResult } from '../api/client';
import { formatDate, relativeDate } from '../utils/relativeDate';

interface Props {
  job: JobResult;
  sourceName: string;
  sourceNames?: Record<string, string>;
  onMark: (mark: JobMark | null) => void;
}

const scoreClass = (s: number) => (s >= 80 ? 'score--high' : s >= 60 ? 'score--mid' : 'score--low');

export default function JobCard({ job, sourceName, sourceNames = {}, onMark }: Props) {
  const saved = job.mark === 'saved';
  const hidden = job.mark === 'not_relevant';
  return (
    <article className={`job-card${hidden ? ' job-card--dim' : ''}${job.unsuitable ? ' job-card--unsuitable' : ''}`}>
      <header className="job-card__header">
        <div className="job-card__heading">
          {job.score !== null ? (
            <span className={`score ${scoreClass(job.score)}`} aria-label={t('results.scoreLabel', { score: job.score })}>
              {job.score}
            </span>
          ) : (
            <span className="score score--none" title={t('results.noScore')} aria-label={t('results.noScore')}>
              –
            </span>
          )}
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
        </div>
        <span className="badge badge--source">
          {job.publisher && job.publisher !== sourceName
            ? t('results.sourceVia', { source: sourceName, publisher: job.publisher })
            : t('results.source', { source: sourceName })}
        </span>
      </header>

      {job.unsuitable && (
        <p className="job-card__warning" role="note">
          <strong>{t('results.unsuitable')}</strong>
          {job.unsuitable_reason && <>: {job.unsuitable_reason}</>}
        </p>
      )}

      {(job.reasons.length > 0 || job.gaps.length > 0) && (
        <div className="job-card__analysis">
          {job.reasons.length > 0 && (
            <section>
              <h4>{t('results.reasonsHeading')}</h4>
              <ul>
                {job.reasons.map((r, i) => (
                  <li key={i}>{r}</li>
                ))}
              </ul>
            </section>
          )}
          {job.gaps.length > 0 && (
            <section>
              <h4>{t('results.gapsHeading')}</h4>
              <ul>
                {job.gaps.map((g, i) => (
                  <li key={i}>{g}</li>
                ))}
              </ul>
            </section>
          )}
        </div>
      )}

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

      {job.also_on.length > 0 && (
        <p className="small job-card__also">
          {t('results.alsoOn')}{' '}
          {job.also_on.map((l, i) => (
            <span key={l.url}>
              {i > 0 && ', '}
              <a href={l.url} target="_blank" rel="noopener noreferrer">
                <bdi>{l.publisher ?? sourceNames[l.source] ?? l.source}</bdi>
                <span className="visually-hidden"> {t('results.opensNewTab')}</span>
              </a>
            </span>
          ))}
        </p>
      )}

      <footer className="job-card__footer">
        <a className="job-card__link" href={job.url} target="_blank" rel="noopener noreferrer">
          {t('results.openPosting')}
          <span className="visually-hidden"> {t('results.opensNewTab')}</span>
          <svg className="icon-dir" viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
            <path d="M9 6l6 6-6 6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
          </svg>
        </a>
        <div className="row">
          {hidden ? (
            <>
              <span className="muted small">{t('results.markedNotRelevant')}</span>
              <button type="button" className="btn btn--small" onClick={() => onMark(null)}>
                {t('results.undo')}
              </button>
            </>
          ) : (
            <>
              <button
                type="button"
                className={`btn btn--small${saved ? ' btn--active' : ''}`}
                aria-pressed={saved}
                onClick={() => onMark(saved ? null : 'saved')}
              >
                {saved ? `★ ${t('results.saved')}` : `☆ ${t('results.save')}`}
              </button>
              <button type="button" className="btn btn--small" onClick={() => onMark('not_relevant')}>
                {t('results.notRelevant')}
              </button>
            </>
          )}
        </div>
      </footer>
    </article>
  );
}
