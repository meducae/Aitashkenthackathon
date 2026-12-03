// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest';

import { messages, useTranslations } from '../i18n';

interface Tree {
  readonly [key: string]: string | Tree;
}

/** `[dotted.key, text]` for every message. */
function leaves(tree: Tree, prefix = ''): Array<[string, string]> {
  return Object.entries(tree).flatMap(([key, value]): Array<[string, string]> => {
    const path = prefix ? `${prefix}.${key}` : key;
    return typeof value === 'string' ? [[path, value]] : leaves(value, path);
  });
}

// useTranslations holds no React state, so these tests call it directly instead of rendering a component.
describe('useTranslations', () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it('reads a namespace, follows dotted keys and fills {name} placeholders', () => {
    expect(useTranslations('ds.pagination')('next')).toBe('Keyingi');
    expect(useTranslations('ds')('confirm.failed')).toBe('Amal bajarilmadi. Hech narsa oʻzgarmadi.');
    expect(useTranslations('ds.stepper')('position', { position: 2, total: 4 })).toBe('2-qadam, 4 tadan');
    expect(useTranslations('ds.permissionDenied')('grantedBy', { grantor: 'administrator' })).toBe(
      'Ruxsatni administrator beradi.',
    );
  });

  it('returns the same function for a namespace every time', () => {
    expect(useTranslations('ds.table')).toBe(useTranslations('ds.table'));
  });

  it('throws under test on an unknown key, a key that names a group, and a missing placeholder value', () => {
    expect(() => useTranslations('ds')('missing')).toThrow('Unknown message key "ds.missing"');
    expect(() => useTranslations('ds.unknown')('label')).toThrow('Unknown message key "ds.unknown.label"');
    expect(() => useTranslations('ds')('notice')).toThrow('Unknown message key "ds.notice"');
    expect(() => useTranslations('ds')('toString')).toThrow('Unknown message key "ds.toString"');
    expect(() => useTranslations('ds.permissionDenied')('requiredRole')).toThrow('needs a value for {role}');
  });

  it('falls back to the key path, or leaves the placeholder, in production', () => {
    vi.stubEnv('MODE', 'production');
    vi.stubEnv('DEV', false);

    expect(useTranslations('ds')('missing')).toBe('ds.missing');
    expect(useTranslations('ds.permissionDenied')('requiredRole')).toBe('Kerakli rol: {role}');
  });
});

describe('design-system catalog', () => {
  it('uses only {name} placeholders, the one syntax the formatter implements (no plural, select or quoting)', () => {
    const unsupported = leaves(messages).filter(
      ([, text]) => /[{}]/.test(text.replace(/\{[A-Za-z_]\w*\}/g, '')) || text.includes("'"),
    );
    expect(unsupported).toEqual([]);
  });

  it('writes Uzbek Latin with ʻ and ʼ, never ASCII or curly apostrophes', () => {
    expect(leaves(messages).filter(([, text]) => /['‘’`]/.test(text))).toEqual([]);
  });

  it('carries no showcase section and no UZEX product names', () => {
    expect(Object.keys(messages.ds)).not.toContain('showcase');
    expect(leaves(messages).filter(([, text]) => /uzex|nexus|kubi|tarozi/i.test(text))).toEqual([]);
  });
});
