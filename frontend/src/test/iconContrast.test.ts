import { describe, it, expect } from 'vitest';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative, resolve } from 'node:path';

// Audit R2-C-03 (WCAG 1.4.11): Symbolknöpfe in red-400/blue-400 erreichen auf
// Weiß nur 2,5–2,8:1 (nötig 3:1). R1-C-02 hat nur gray-400 zentral angehoben.
// Rot und Blau für Symbole und Texte ab -600 (Hover -800).
const SRC = resolve(__dirname, '..');
const WEAK = /\btext-(red|blue)-(300|400)\b/g;

function tsxFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) return tsxFiles(p);
    return p.endsWith('.tsx') && !p.includes('.test.') ? [p] : [];
  });
}

describe('Audit R2-C-03: Symbolfarben mit genug Kontrast', () => {
  it('keine text-red-400/text-blue-400 (und heller) in Komponenten', () => {
    const hits = tsxFiles(SRC).flatMap((f) =>
      readFileSync(f, 'utf8').split('\n').flatMap((line, i) =>
        [...line.matchAll(WEAK)].map((m) => `${relative(SRC, f)}:${i + 1} ${m[0]}`)));
    expect(hits).toEqual([]);
  });
});
