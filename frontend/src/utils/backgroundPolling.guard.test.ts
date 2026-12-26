import { describe, it, expect } from 'vitest';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative, resolve } from 'node:path';

// Audit 2026-12 (R2-E1-01): Abfragen ohne Nutzeraktion (setInterval-Takt,
// Rückkehr in den Tab, Fensterfokus) müssen mit BACKGROUND_REQUEST laufen —
// sonst verlängert jede davon über 401 → /auth/refresh das Refresh-Cookie,
// und die Leerlaufgrenze (REFRESH_TOKEN_IDLE_HOURS) greift bei offener Seite nie.
// Der Wächter liest jeden Rückruf eines setInterval und jeden Handler für
// 'visibilitychange'/'focus': ruft er das Backend (apiClient oder eine
// fetch…/load…/check…/refresh…/reload…-Funktion), muss BACKGROUND_REQUEST darin stehen.

const SRC = resolve(__dirname, '..');

function sourceFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) return sourceFiles(p);
    if (!/\.(ts|tsx)$/.test(name) || /\.test\.(ts|tsx)$/.test(name) || name.endsWith('.d.ts')) return [];
    return [p];
  });
}

/** Text ab `start` (eine öffnende Klammer) bis zur passenden schließenden. */
function balanced(text: string, start: number): string {
  const open = text[start];
  const close = open === '(' ? ')' : open === '{' ? '}' : null;
  if (!close) return '';
  let depth = 0;
  for (let i = start; i < text.length; i++) {
    if (text[i] === open) depth++;
    else if (text[i] === close) {
      depth--;
      if (depth === 0) return text.slice(start, i + 1);
    }
  }
  return text.slice(start);
}

const CALLS_BACKEND = /apiClient\s*[.(]|\b(?:fetch|load|check|refresh|reload)\w*\s*\(/i;

/** Rückrufe ohne Nutzeraktion: setInterval-Argumente und benannte Handler. */
function backgroundCallbacks(text: string): string[] {
  const bodies: string[] = [];
  for (const m of text.matchAll(/setInterval\s*\(/g)) {
    bodies.push(balanced(text, m.index! + m[0].length - 1));
  }
  for (const m of text.matchAll(/addEventListener\(\s*['"](visibilitychange|focus)['"]\s*,\s*([A-Za-z_$][\w$]*|\(|function)/g)) {
    const handler = m[2];
    if (/^[A-Za-z_$]/.test(handler) && handler !== 'function') {
      const def = new RegExp(`(?:const|let|function)\\s+${handler}\\b[^=({]*(?:=\\s*)?`).exec(text);
      if (def) {
        const after = text.indexOf('{', def.index + def[0].length);
        // Pfeilfunktion ohne Block: `const onFocus = () => load(X);`
        const arrowExpr = /=>\s*([^\s{;][^;\n]*)/.exec(text.slice(def.index, def.index + 200));
        if (arrowExpr && (after < 0 || def.index + arrowExpr.index < after)) {
          bodies.push(arrowExpr[1]);
        } else if (after >= 0) {
          bodies.push(balanced(text, after));
        }
      } else {
        bodies.push(`<<Handler ${handler} nicht gefunden>> fetch(`);
      }
    } else {
      bodies.push(balanced(text, m.index! + m[0].length - 1));
    }
  }
  return bodies;
}

describe('Wächter: Hintergrundabfragen tragen BACKGROUND_REQUEST', () => {
  const files = sourceFiles(SRC);

  it('jede Polling-/Sichtbarkeits-/Fokus-Abfrage nutzt das Kennzeichen', () => {
    const offenders: string[] = [];
    for (const file of files) {
      const text = readFileSync(file, 'utf8');
      for (const body of backgroundCallbacks(text)) {
        if (CALLS_BACKEND.test(body) && !body.includes('BACKGROUND_REQUEST')) {
          offenders.push(`${relative(SRC, file)}: ${body.slice(0, 120).replace(/\s+/g, ' ')}`);
        }
      }
    }
    expect(offenders).toEqual([]);
  });

  it('findet die bekannten Stellen (Wächter sieht überhaupt etwas)', () => {
    const withBackground = files
      .filter((f) => backgroundCallbacks(readFileSync(f, 'utf8')).some((b) => b.includes('BACKGROUND_REQUEST')))
      .map((f) => relative(SRC, f))
      .sort();
    expect(withBackground).toEqual(
      ['components/BackupStatusBanner.tsx', 'components/Layout.tsx', 'components/StampWidget.tsx'],
    );
  });

  it('erkennt einen vergessenen Polling-Aufruf', () => {
    const bad = `const id = setInterval(() => { if (!document.hidden) fetchCounts(); }, 60000);
      const onVisible = () => { apiClient.get('/x'); };
      document.addEventListener('visibilitychange', onVisible);`;
    const bodies = backgroundCallbacks(bad);
    expect(bodies.filter((b) => CALLS_BACKEND.test(b) && !b.includes('BACKGROUND_REQUEST'))).toHaveLength(2);
  });
});
