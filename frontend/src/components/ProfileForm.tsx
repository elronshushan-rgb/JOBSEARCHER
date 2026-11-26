import { useState } from 'react';
import { t } from '../i18n';
import {
  JOB_SCOPES,
  SENIORITIES,
  WORK_MODES,
  type CandidateProfile,
  type RoleTitle,
  type WorkMode,
} from '../api/client';
import TagEditor from './TagEditor';
import Alert from './Alert';

interface Props {
  initial: CandidateProfile;
  saving: boolean;
  onSave: (profile: CandidateProfile, thenSearch: boolean) => void;
}

const citySuggestions = () => t('profile.citySuggestions').split(',');

export function validateProfile(p: CandidateProfile): string | null {
  const roles = p.roles.filter((r) => r.title_he.trim() || r.title_en.trim());
  if (roles.length === 0 || roles.some((r) => !r.title_he.trim() || !r.title_en.trim())) {
    return t('profile.errorNoRoles');
  }
  if (p.preferences.work_modes.length === 0) return t('profile.errorNoWorkMode');
  return null;
}

export default function ProfileForm({ initial, saving, onSave }: Props) {
  const [p, setP] = useState<CandidateProfile>(initial);
  const [error, setError] = useState<string | null>(null);
  const [dirty, setDirty] = useState(false);

  const update = (patch: Partial<CandidateProfile>) => {
    setP((prev) => ({ ...prev, ...patch }));
    setDirty(true);
  };
  const updatePrefs = (patch: Partial<CandidateProfile['preferences']>) =>
    update({ preferences: { ...p.preferences, ...patch } });
  const updateRole = (i: number, patch: Partial<RoleTitle>) =>
    update({ roles: p.roles.map((r, j) => (j === i ? { ...r, ...patch } : r)) });
  const toggleMode = (m: WorkMode) =>
    updatePrefs({
      work_modes: p.preferences.work_modes.includes(m)
        ? p.preferences.work_modes.filter((x) => x !== m)
        : WORK_MODES.filter((x) => x === m || p.preferences.work_modes.includes(x)),
    });

  const submit = (thenSearch: boolean) => {
    // Drop fully empty role rows before validating.
    const cleaned = { ...p, roles: p.roles.filter((r) => r.title_he.trim() || r.title_en.trim()) };
    const err = validateProfile(cleaned);
    setError(err);
    if (err) return;
    setDirty(false);
    onSave(cleaned, thenSearch);
  };

  return (
    <form
      className="stack"
      onSubmit={(e) => {
        e.preventDefault();
        submit(false);
      }}
      noValidate
    >
      <div className="field">
        <label className="field__label" htmlFor="summary">
          {t('profile.summary')}
        </label>
        <textarea
          id="summary"
          className="input"
          rows={3}
          dir="auto"
          value={p.summary_he}
          onChange={(e) => update({ summary_he: e.target.value })}
        />
      </div>

      <fieldset className="field">
        <legend className="field__label">{t('profile.rolesHeading')}</legend>
        <p className="muted small field__hint">{t('profile.rolesHint')}</p>
        <ul className="roles">
          {p.roles.map((r, i) => (
            <li key={i} className="roles__row">
              <input
                className="input"
                dir="rtl"
                aria-label={t('profile.roleHe')}
                placeholder={t('profile.roleHe')}
                value={r.title_he}
                onChange={(e) => updateRole(i, { title_he: e.target.value })}
              />
              <input
                className="input"
                dir="ltr"
                aria-label={t('profile.roleEn')}
                placeholder={t('profile.roleEn')}
                value={r.title_en}
                onChange={(e) => updateRole(i, { title_en: e.target.value })}
              />
              <button
                type="button"
                className="btn btn--icon"
                aria-label={t('profile.removeRole', { title: r.title_he || r.title_en })}
                onClick={() => update({ roles: p.roles.filter((_, j) => j !== i) })}
              >
                ×
              </button>
            </li>
          ))}
        </ul>
        <button
          type="button"
          className="btn"
          onClick={() => update({ roles: [...p.roles, { title_he: '', title_en: '' }] })}
          disabled={p.roles.length >= 8}
        >
          {t('profile.addRole')}
        </button>
      </fieldset>

      <div className="grid-2">
        <div className="field">
          <label className="field__label" htmlFor="seniority">
            {t('profile.seniority')}
          </label>
          <select
            id="seniority"
            className="input"
            value={p.seniority}
            onChange={(e) => update({ seniority: e.target.value as CandidateProfile['seniority'] })}
          >
            {SENIORITIES.map((s) => (
              <option key={s} value={s}>
                {t(`seniority.${s}`)}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label className="field__label" htmlFor="years">
            {t('profile.yearsExperience')}
          </label>
          <input
            id="years"
            className="input"
            type="number"
            min={0}
            max={60}
            step={0.5}
            value={p.years_experience ?? ''}
            onChange={(e) =>
              update({ years_experience: e.target.value === '' ? null : Math.min(60, Math.max(0, Number(e.target.value))) })
            }
          />
        </div>
      </div>

      <TagEditor
        label={t('profile.technicalSkills')}
        values={p.technical_skills}
        onChange={(v) => update({ technical_skills: v })}
      />
      <TagEditor label={t('profile.softSkills')} values={p.soft_skills} onChange={(v) => update({ soft_skills: v })} />
      <TagEditor label={t('profile.domains')} values={p.domains} onChange={(v) => update({ domains: v })} />
      <TagEditor
        label={t('profile.certifications')}
        values={p.certifications}
        onChange={(v) => update({ certifications: v })}
      />

      <div className="grid-2">
        <section className="field">
          <h3 className="field__label">{t('profile.education')}</h3>
          {p.education.length === 0 ? (
            <p className="muted small">{t('profile.noItems')}</p>
          ) : (
            <ul className="plain-list">
              {p.education.map((e, i) => (
                <li key={i}>
                  <bdi>{e.degree}</bdi>
                  {e.institution && (
                    <>
                      {' · '}
                      <bdi>{e.institution}</bdi>
                    </>
                  )}
                  {e.year && (
                    <>
                      {' · '}
                      <bdi>{e.year}</bdi>
                    </>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
        <section className="field">
          <h3 className="field__label">{t('profile.languagesHeading')}</h3>
          {p.languages.length === 0 ? (
            <p className="muted small">{t('profile.noItems')}</p>
          ) : (
            <ul className="plain-list">
              {p.languages.map((l, i) => (
                <li key={i}>
                  <bdi>{l.language}</bdi>
                  {l.level && (
                    <>
                      {' — '}
                      <bdi>{l.level}</bdi>
                    </>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <h3>{t('profile.preferencesHeading')}</h3>
      <TagEditor
        label={t('profile.locations')}
        hint={t('profile.locationsHint')}
        values={p.preferences.locations}
        onChange={(v) => updatePrefs({ locations: v })}
        suggestions={citySuggestions()}
      />
      <div className="grid-2">
        <fieldset className="field">
          <legend className="field__label">{t('profile.workModes')}</legend>
          <div className="row">
            {WORK_MODES.map((m) => (
              <label key={m} className="check">
                <input
                  type="checkbox"
                  checked={p.preferences.work_modes.includes(m)}
                  onChange={() => toggleMode(m)}
                />
                {t(`workMode.${m}`)}
              </label>
            ))}
          </div>
        </fieldset>
        <fieldset className="field">
          <legend className="field__label">{t('profile.jobScope')}</legend>
          <div className="row">
            {JOB_SCOPES.map((s) => (
              <label key={s} className="check">
                <input
                  type="radio"
                  name="job_scope"
                  checked={p.preferences.job_scope === s}
                  onChange={() => updatePrefs({ job_scope: s })}
                />
                {t(`jobScope.${s}`)}
              </label>
            ))}
          </div>
        </fieldset>
      </div>

      {error && <Alert kind="error">{error}</Alert>}
      {dirty && !error && <p className="muted small" role="status">{t('profile.unsaved')}</p>}

      <div className="row form-actions">
        <button type="button" className="btn btn--primary" disabled={saving} onClick={() => submit(true)}>
          {t('profile.saveAndSearch')}
        </button>
        <button type="submit" className="btn" disabled={saving}>
          {saving ? t('profile.saving') : t('profile.save')}
        </button>
      </div>
    </form>
  );
}
