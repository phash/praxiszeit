import { describe, it, expect } from 'vitest';

// Audit R4-C-04: Tailwind v4 erzeugt für unbekannte Klassen still kein CSS. `z-modal` (kein
// z-index-Namensraum im Theme) ließ „Antrag bearbeiten“ unter Kopfleiste und Handy-Navigation
// liegen; `animate-in slide-in-from-right` (Plugin nicht installiert) wirkte nie.
const sources = import.meta.glob(['../**/*.tsx', '../**/*.ts', '!../**/*.test.tsx', '!../**/*.test.ts', '!../test/**'], {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>;

// Eingebaute Animationen von Tailwind v4; eigene über `--animate-*` in index.css @theme.
const BUILTIN_ANIMATIONS = new Set(['animate-spin', 'animate-ping', 'animate-pulse', 'animate-bounce', 'animate-none']);

function findings(pattern: RegExp, allowed: (token: string) => boolean): string[] {
  const out: string[] = [];
  for (const [path, src] of Object.entries(sources)) {
    for (const m of src.matchAll(pattern)) {
      if (!allowed(m[1])) out.push(`${path}: ${m[1]}`);
    }
  }
  return out;
}

describe('Tailwind-Klassen, die kein CSS erzeugen', () => {
  it('Quellen gefunden', () => {
    expect(Object.keys(sources).length).toBeGreaterThan(50);
  });

  it('z-Klassen nur als Zahl oder [Wert] (kein Theme-Name wie z-modal)', () => {
    // Präfixe wie `lg:`/`max-lg:` erlaubt; `z-index` in CSS-Texten ist keine Klasse.
    const bad = findings(/(?<![\w-])(?:[\w-]+:)*-?(z-[a-z][\w-]*)/g, (t) => t === 'z-index' || t === 'z-auto');
    expect(bad).toEqual([]);
  });

  it('animate-Klassen nur eingebaute (Plugin tailwindcss-animate fehlt)', () => {
    const bad = findings(/(?<![\w-])(?:[\w-]+:)*(animate-[a-z][\w-]*)/g, (t) => BUILTIN_ANIMATIONS.has(t));
    const pluginOnly = findings(/(?<![\w-])((?:slide-in-from|slide-out-to|fade-in|fade-out|zoom-in|zoom-out)(?:-[\w-]+)?)(?![\w-])/g, () => false);
    expect([...bad, ...pluginOnly]).toEqual([]);
  });
});
