import { t } from '../i18n';
import type { SearchResponse } from '../api/client';

type Link = SearchResponse['search_links'][number];

/** Ready-made searches on sites the app does not fetch from (LinkedIn, Israeli boards). */
export default function SearchLinks({ links }: { links: Link[] }) {
  const bySite = new Map<string, { name: string; links: Link[] }>();
  for (const l of links) {
    const entry = bySite.get(l.site) ?? { name: l.site_name, links: [] };
    entry.links.push(l);
    bySite.set(l.site, entry);
  }
  return (
    <section className="stack-sm">
      <h3>{t('results.searchLinksHeading')}</h3>
      <p className="muted small">{t('results.searchLinksHint')}</p>
      <div className="search-links">
        {[...bySite.entries()].map(([site, { name, links: siteLinks }]) => (
          <div key={site} className="search-links__site">
            <h4>{t('results.searchLinksSite', { site: name })}</h4>
            <ul className="link-list">
              {siteLinks.map((l) => (
                <li key={l.url}>
                  <a href={l.url} target="_blank" rel="noopener noreferrer">
                    <bdi>{l.label}</bdi>
                    <span className="visually-hidden"> {t('results.opensNewTab')}</span>
                  </a>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </section>
  );
}
