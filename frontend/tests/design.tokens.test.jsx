/**
 * WCAG contrast guarantees for the design tokens, checked in BOTH themes by parsing the
 * light-dark() pairs in src/design/tokens.css.
 */
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

// Vitest stubs CSS imports (even ?raw), so read the file directly. Tests run from frontend/.
const css = readFileSync(resolve(process.cwd(), 'src/design/tokens.css'), 'utf8');

function readTokens() {
  const tokens = {};
  const pattern = /--ds-([\w-]+):\s*light-dark\((#[0-9a-fA-F]{6}),\s*(#[0-9a-fA-F]{6})\)/g;
  for (const [, name, light, dark] of css.matchAll(pattern)) {
    tokens[name] = { light, dark };
  }
  return tokens;
}

function luminance(hex) {
  const channels = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  const [r, g, b] = channels.map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a, b) {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

const TEXT_AA = 4.5;
const NON_TEXT = 3;

// [foreground, background, minimum ratio]
const PAIRS = [
  ...['text-1', 'text-2', 'text-3'].flatMap((fg) =>
    ['surface-1', 'surface-2', 'page'].map((bg) => [fg, bg, TEXT_AA]),
  ),
  ['text-1', 'surface-3', TEXT_AA],
  ['text-2', 'surface-3', TEXT_AA],
  ['text-1', 'control-thumb', TEXT_AA],
  ['text-2', 'control-track', TEXT_AA],
  ['accent-ink', 'accent', TEXT_AA],
  ['accent-ink', 'accent-hover', TEXT_AA],
  ['accent-ink', 'metal-hi', TEXT_AA],
  ['accent-ink', 'metal-lo', TEXT_AA],
  ['accent-text', 'surface-1', TEXT_AA],
  ['accent-text', 'accent-tint', TEXT_AA],
  ['focus-ring', 'surface-1', NON_TEXT],
  ['focus-ring', 'page', NON_TEXT],
  ...['approve', 'review', 'reject'].flatMap((tone) => [
    [`${tone}-ink`, `${tone}-tint`, TEXT_AA],
    [`${tone}-ink`, 'surface-1', TEXT_AA],
    [tone, 'surface-1', NON_TEXT],
  ]),
  ['viz-adverse', 'surface-1', NON_TEXT],
  ['viz-mitigating', 'surface-1', NON_TEXT],
  ['viz-marker', 'surface-1', NON_TEXT],
];

describe('design tokens', () => {
  const tokens = readTokens();

  it('defines every token referenced by the contrast pairs', () => {
    for (const [fg, bg] of PAIRS) {
      expect(tokens[fg], `--ds-${fg}`).toBeDefined();
      expect(tokens[bg], `--ds-${bg}`).toBeDefined();
    }
  });

  for (const mode of ['light', 'dark']) {
    it.each(PAIRS)(`${mode}: --ds-%s on --ds-%s meets %s:1`, (fg, bg, min) => {
      const ratio = contrast(tokens[fg][mode], tokens[bg][mode]);
      expect(ratio).toBeGreaterThanOrEqual(min);
    });
  }
});
