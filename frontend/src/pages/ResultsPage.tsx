import { useEffect, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { t } from '../i18n';
import { api, ApiError, type SearchResponse } from '../api/client';
import Alert from '../components/Alert';
import Spinner from '../components/Spinner';
import JobCard from '../components/JobCard';
import SourceNotices from '../components/SourceNotices';

export const POLL_INTERVAL_MS = 1500;
const isActive = (s?: SearchResponse) => s?.status === 'pending' || s?.status === 'running';

export default function ResultsPage() {
  const qc = useQueryClient();
  const location = useLocation();
  const navigate = useNavigate();
  const [searchId, setSearchId] = useState<string | null>(null);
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

  const latestCode = latest.error instanceof ApiError ? latest.error.code : null;
  const data = search.data;
  const running = start.isPending || isActive(data);

  let body: JSX.Element;
  if (start.isError) {
    body = <Alert kind="error">{start.error instanceof ApiError ? start.error.message : t('errors.unknown')}</Alert>;
  } else if (running) {
    body = <Spinner label={t('results.searching')} />;
  } else if (data?.status === 'failed') {
    body = <Alert kind="error">{t('results.searchFailed')}</Alert>;
  } else if (data) {
    const names = Object.fromEntries(data.sources.map((s) => [s.source, s.display_name]));
    body = (
      <>
        <SourceNotices sources={data.sources} />
        {data.sources.length === 0 && <Alert kind="info">{t('results.noSourcesEnabled')}</Alert>}
        {data.jobs.length > 0 ? (
          <>
            <p className="muted">{t('results.count', { count: new Intl.NumberFormat('he-IL').format(data.jobs.length) })}</p>
            <div className="job-list">
              {data.jobs.map((j) => (
                <JobCard key={j.id} job={j} sourceName={names[j.source] ?? j.source} />
              ))}
            </div>
          </>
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
