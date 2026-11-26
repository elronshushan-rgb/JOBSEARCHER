import he from './he.json';

/**
 * Minimal typed translation helper. All UI strings live in he.json; components must call
 * t() instead of hardcoding text. To add English later, add en.json with the same shape
 * and switch `messages` by locale.
 */
type Messages = typeof he;

type Leaves<T, P extends string = ''> = {
  [K in keyof T & string]: T[K] extends string
    ? `${P}${K}`
    : Leaves<T[K], `${P}${K}.`>;
}[keyof T & string];

export type MessageKey = Leaves<Messages>;

export const locale = 'he-IL';
const messages: Messages = he;

export function t(key: MessageKey, params?: Record<string, string | number>): string {
  let node: unknown = messages;
  for (const part of key.split('.')) {
    if (typeof node !== 'object' || node === null || !(part in node)) return key;
    node = (node as Record<string, unknown>)[part];
  }
  if (typeof node !== 'string') return key;
  if (!params) return node;
  return node.replace(/\{(\w+)\}/g, (_, name: string) =>
    name in params ? String(params[name]) : `{${name}}`,
  );
}
