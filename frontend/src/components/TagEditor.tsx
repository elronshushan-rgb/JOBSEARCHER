import { useId, useState, type KeyboardEvent } from 'react';
import { t } from '../i18n';

interface Props {
  label: string;
  values: string[];
  onChange: (values: string[]) => void;
  hint?: string;
  suggestions?: string[];
}

/** Editable list of chips. Enter or comma adds; duplicates (case-insensitive) are ignored. */
export default function TagEditor({ label, values, onChange, hint, suggestions }: Props) {
  const [draft, setDraft] = useState('');
  const id = useId();
  const listId = `${id}-suggestions`;

  const add = () => {
    const v = draft.trim().replace(/\s+/g, ' ');
    if (v && !values.some((x) => x.toLocaleLowerCase() === v.toLocaleLowerCase())) {
      onChange([...values, v]);
    }
    setDraft('');
  };

  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter' || e.key === ',') {
      e.preventDefault();
      add();
    } else if (e.key === 'Backspace' && !draft && values.length > 0) {
      onChange(values.slice(0, -1));
    }
  };

  return (
    <fieldset className="field">
      <legend className="field__label">{label}</legend>
      {hint && <p className="muted small field__hint">{hint}</p>}
      <ul className="chips" aria-label={label}>
        {values.length === 0 && <li className="muted small">{t('profile.noItems')}</li>}
        {values.map((v) => (
          <li key={v} className="chip">
            <bdi>{v}</bdi>
            <button
              type="button"
              className="chip__remove"
              aria-label={t('tags.remove', { value: v })}
              onClick={() => onChange(values.filter((x) => x !== v))}
            >
              ×
            </button>
          </li>
        ))}
      </ul>
      <div className="row">
        <input
          id={id}
          className="input"
          dir="auto"
          value={draft}
          placeholder={t('tags.placeholder')}
          aria-label={t('tags.inputLabel', { label })}
          list={suggestions ? listId : undefined}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={onKeyDown}
        />
        <button type="button" className="btn" onClick={add} disabled={!draft.trim()}>
          {t('tags.add')}
        </button>
      </div>
      {suggestions && (
        <datalist id={listId}>
          {suggestions.map((s) => (
            <option key={s} value={s} />
          ))}
        </datalist>
      )}
    </fieldset>
  );
}
