import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { screen } from '@testing-library/react';
import App from '../App';
import { renderWithProviders } from '../test-utils';
import { t } from '../i18n';
import he from '../i18n/he.json';

const HEBREW = /[֐-׿]/;

describe('RTL Hebrew shell', () => {
  it('index.html declares lang="he" and dir="rtl" on the root', () => {
    const html = readFileSync(join(__dirname, '../../index.html'), 'utf8');
    expect(html).toMatch(/<html[^>]*lang="he"/);
    expect(html).toMatch(/<html[^>]*dir="rtl"/);
  });

  it('renders Hebrew strings from the translation file', () => {
    renderWithProviders(<App />, { route: '/upload' });
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(t('app.title'));
    expect(screen.getByRole('heading', { level: 2 })).toHaveTextContent(t('upload.heading'));
    expect(screen.getByRole('link', { name: t('nav.results') })).toBeInTheDocument();
    expect(t('app.title')).toMatch(HEBREW);
  });

  it('every UI string in he.json contains Hebrew', () => {
    const walk = (node: unknown, path: string): void => {
      if (typeof node === 'string') {
        expect(node, path).toMatch(HEBREW);
      } else if (node && typeof node === 'object') {
        for (const [k, v] of Object.entries(node)) walk(v, `${path}.${k}`);
      }
    };
    walk(he, 'he');
  });

  it('every UI string starts with a Hebrew letter (first strong char sets paragraph direction)', () => {
    // A string whose first strong character is Latin renders LTR inside dir="auto"/<bdi>
    // and confuses plain-text consumers; keep Hebrew first and embed Latin terms later.
    const firstStrong = /[A-Za-z\u05D0-\u05EA]/;
    const walk = (node: unknown, path: string): void => {
      if (typeof node === 'string') {
        expect(node.match(firstStrong)?.[0], path).toMatch(HEBREW);
      } else if (node && typeof node === 'object') {
        for (const [k, v] of Object.entries(node)) walk(v, `${path}.${k}`);
      }
    };
    walk(he, 'he');
  });

  it('stylesheets use logical properties, not physical left/right', () => {
    const files: string[] = [];
    const collect = (dir: string) => {
      for (const name of readdirSync(dir)) {
        const p = join(dir, name);
        if (statSync(p).isDirectory()) collect(p);
        else if (p.endsWith('.css')) files.push(p);
      }
    };
    collect(join(__dirname, '..'));
    const physical =
      /(^|[\s;{])(margin|padding|border)-(left|right)\b|(^|[\s;{])(left|right)\s*:|text-align\s*:\s*(left|right)|float\s*:\s*(left|right)/m;
    for (const f of files) {
      const css = readFileSync(f, 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
      expect(css, f).not.toMatch(physical);
    }
  });
});
