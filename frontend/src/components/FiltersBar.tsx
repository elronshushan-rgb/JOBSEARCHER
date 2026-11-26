import { t } from '../i18n';
import { AGE_OPTIONS, DEFAULT_FILTERS, isDefault, type ResultFilters } from '../utils/filters';

interface Props {
  value: ResultFilters;
  onChange: (f: ResultFilters) => void;
  sources: { id: string; name: string }[];
  locations: string[];
  showScore: boolean;
}

export default function FiltersBar({ value, onChange, sources, locations, showScore }: Props) {
  const set = <K extends keyof ResultFilters>(k: K, v: ResultFilters[K]) => onChange({ ...value, [k]: v });
  return (
    <section className="filters" aria-label={t('filters.heading')}>
      <div className="field">
        <label className="field__label" htmlFor="f-source">{t('filters.source')}</label>
        <select id="f-source" className="input" value={value.source} onChange={(e) => set('source', e.target.value)}>
          <option value="">{t('filters.all')}</option>
          {sources.map((s) => (
            <option key={s.id} value={s.id}>{s.name}</option>
          ))}
        </select>
      </div>
      <div className="field">
        <label className="field__label" htmlFor="f-location">{t('filters.location')}</label>
        <select id="f-location" className="input" dir="auto" value={value.location} onChange={(e) => set('location', e.target.value)}>
          <option value="">{t('filters.all')}</option>
          {locations.map((l) => (
            <option key={l} value={l}>{l}</option>
          ))}
        </select>
      </div>
      <div className="field">
        <label className="field__label" htmlFor="f-age">{t('filters.posted')}</label>
        <select id="f-age" className="input" value={value.maxAgeDays} onChange={(e) => set('maxAgeDays', Number(e.target.value))}>
          <option value={0}>{t('filters.postedAny')}</option>
          {AGE_OPTIONS.map((d) => (
            <option key={d} value={d}>{t('filters.postedDays', { days: d })}</option>
          ))}
        </select>
      </div>
      {showScore && (
        <div className="field">
          <label className="field__label" htmlFor="f-score">{t('filters.minScore', { score: value.minScore })}</label>
          <input
            id="f-score"
            type="range"
            min={0}
            max={100}
            step={5}
            value={value.minScore}
            onChange={(e) => set('minScore', Number(e.target.value))}
          />
        </div>
      )}
      <fieldset className="field">
        <legend className="field__label">{t('filters.show')}</legend>
        <label className="check">
          <input type="checkbox" checked={value.savedOnly} onChange={(e) => set('savedOnly', e.target.checked)} />
          {t('filters.savedOnly')}
        </label>
        <label className="check">
          <input type="checkbox" checked={value.showNotRelevant} onChange={(e) => set('showNotRelevant', e.target.checked)} />
          {t('filters.showNotRelevant')}
        </label>
      </fieldset>
      {!isDefault(value) && (
        <button type="button" className="btn btn--link filters__clear" onClick={() => onChange(DEFAULT_FILTERS)}>
          {t('results.clearFilters')}
        </button>
      )}
    </section>
  );
}
