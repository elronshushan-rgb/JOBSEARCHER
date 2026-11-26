import { useEffect, useMemo, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { t } from '../i18n';
import { api, ApiError, type JobMark, type SearchResponse } from '../api/client';
import Alert from '../components/Alert';
import Spinner from '../components/Spinner';
import JobCard from '../components/JobCard';
import SourceNotices from '../components/SourceNotices';
import RankingNotice from '../components/RankingNotice';
import FiltersBar from '../components/FiltersBar';
import { applyFilters, DEFAULT_FILTERS, type ResultFilters } from '../utils/filters';

export const POLL_INTERVAL_MS = 1500;
const isActive = (s?: SearchResponse) => s?.status === 'pending' || s?.status === 'running' || s?.status === 'ranking';

export default function ResultsPage() {
  const qc = useQueryClient();
  const location = useLocation();
  const navigate = useNavigate();
  const [searchId, setSearchId] = useState<string | null>(null);
  const [filters, setFilters] = useState<ResultFilters>(DEFAULT_FILTERS);
  const [markError, setMarkError] = useState(false);
  const autoStarted = useRef(false);

  const latest = useQuery({ queryKey: ['search', 'latest'], queryFn: api.getLatestSearch, retry: false, enabled: !searchId });

  const start = useMutation({
    mutationFn: api.startSearch,
    onSuccess: (s) => {
      qc.setQueryData(['search', s.id], s);
      setSearchId(s.id);
    },
  });

  // Arriving from "save and search" starts a new search once.
  useEffect(() => {
    const wantsStart = (location.state as { startSearch?: boolean } | null)?.startSearch;
    if (wantsStart && !autoStarted.current) {
      autoStarted.current = true;
      navigate(location.pathname, { replace: true, state: null });
      start.mutate();
    }
  }, [location, navigate, start]);

  useEffect(() => {
    if (!searchId && latest.data) setSearchId(latest.data.id);
  }, [latest.data, searchId]);

  const search = useQuery({
    queryKey: ['search', searchId],
    queryFn: () => api.getSearch(searchId!),
    enabled: !!searchId,
    refetchInterval: (q) => (isActive(q.state.data) ? POLL_INTERVAL_MS : false),
  });

  const mark = useMutation({
    mutationFn: (v: { fingerprint: string; status: JobMark | null }) => api.setMark(v.fingerprint, v.status),
    onMutate: (v) => {
      setMarkError(false);
      // Optimistic update; marks are keyed by fingerprint, so update every matching card.
      qc.setQueryData<SearchResponse>(['search', searchId], (old) =>
        old && { ...old, jobs: old.jobs.map((j) => (j.fingerprint === v.fingerprint ? { ...j, mark: v.status } : j)) },
      );
    },
    onError: () => {
      setMarkError(true);
      void qc.invalidateQueries({ queryKey: ['search', searchId] });
    },
  });

  const latestCode = latest.error instanceof ApiError ? latest.error.code : null;
  const data = search.data;
  const running = start.isPending || isActive(data);
  const visible = useMemo(() => (data ? applyFilters(data.jobs, filters) : []), [data, filters]);

  let body: JSX.Element;
  if (start.isError) {
    body = <Alert kind="error">{start.error instanceof ApiError ? start.error.message : t('errors.unknown')}</Alert>;
  } else if (running) {
    body = <Spinner label={data?.status === 'ranking' ? t('results.ranking') : t('results.searching')} />;
  } else if (data?.status === 'failed') {
    body = <Alert kind="error">{t('results.searchFailed')}</Alert>;
  } else if (data) {
    const names = Object.fromEntries(data.sources.map((s) => [s.source, s.display_name]));
    const sourceOptions = [...new Set(data.jobs.map((j) => j.source))].map((id) => ({ id, name: names[id] ?? id }));
    const locations = [...new Set(data.jobs.map((j) => j.location).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'he'));
    const nf = new Intl.NumberFormat('he-IL');
    body = (
      <>
        <SourceNotices sources={data.sources} />
        <RankingNotice state={data.jobs.length > 0 ? data.ranking_status : null} />
        {markError && <Alert kind="error">{t('results.markError')}</Alert>}
        {data.sources.length === 0 && <Alert kind="info">{t('results.noSourcesEnabled')}</Alert>}
        {data.jobs.length > 0 ? (
          <div className="results-layout">
            <FiltersBar
              value={filters}
              onChange={setFilters}
              sources={sourceOptions}
              locations={locations}
              showScore={data.jobs.some((j) => j.score !== null)}
            />
            <div className="stack-sm">
              <p className="muted" role="status">
                {t('results.count', { shown: nf.format(visible.length), total: nf.format(data.jobs.length), found: nf.format(data.total_found) })}
              </p>
              {(() => {
                const c = data.cleanup;
                const filtered = (c.stale ?? 0) + (c.work_mode ?? 0) + (c.job_scope ?? 0);
                return (c.duplicates ?? 0) + filtered > 0 ? (
                  <p className="muted small">
                    {t('results.cleanupSummary', { duplicates: nf.format(c.duplicates ?? 0), filtered: nf.format(filtered) })}
                  </p>
                ) : null;
              })()}
              {visible.length === 0 ? (
                <p className="muted">{t('results.noMatches')}</p>
              ) : (
                <div className="job-list">
                  {visible.map((j) => (
                    <JobCard
                      key={j.id}
                      job={j}
                      sourceName={names[j.source] ?? j.source}
                      sourceNames={names}
                      onMark={(status) => mark.mutate({ fingerprint: j.fingerprint, status })}
                    />
                  ))}
                </div>
              )}
            </div>
          </div>
        ) : (
          data.sources.length > 0 && <p className="muted">{t('results.empty')}</p>
        )}
      </>
    );
  } else if (latestCode === 'RESUME_MISSING' || latestCode === 'PROFILE_MISSING') {
    body = (
      <>
        <p className="muted">{t('results.noProfile')}</p>
        <Link className="btn btn--primary" to="/profile">
          {t('results.goProfile')}
        </Link>
      </>
    );
  } else if (latestCode === 'SEARCH_MISSING') {
    body = <p className="muted">{t('results.noSearch')}</p>;
  } else if (latest.isError) {
    body = <Alert kind="error">{latest.error instanceof ApiError ? latest.error.message : t('errors.unknown')}</Alert>;
  } else {
    body = <Spinner label={t('results.searching')} />;
  }

  const canSearch = !running && latestCode !== 'RESUME_MISSING' && latestCode !== 'PROFILE_MISSING';

  return (
    <section className="card stack">
      <div className="row row--between">
        <h2>{t('results.heading')}</h2>
        {canSearch && (
          <button type="button" className="btn btn--primary" onClick={() => start.mutate()}>
            {data ? t('results.newSearch') : t('results.startSearch')}
          </button>
        )}
      </div>
      {body}
      {data && data.linkedin_links.length > 0 && !running && (
        <section className="stack-sm">
          <h3>{t('results.linkedinHeading')}</h3>
          <p className="muted small">{t('results.linkedinHint')}</p>
          <ul className="link-list">
            {data.linkedin_links.map((l) => (
              <li key={l.url}>
                <a href={l.url} target="_blank" rel="noopener noreferrer">
                  <bdi>{l.label}</bdi>
                  <span className="visually-hidden"> {t('results.opensNewTab')}</span>
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}
    </section>
  );
}
