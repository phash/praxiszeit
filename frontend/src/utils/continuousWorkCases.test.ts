import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { C_CASES } from './continuousWorkCases';

/**
 * R1-D-02: die Falltabelle zu § 4 Satz 3 gibt es zweimal (Backend-Tests und
 * Frontend-Zwilling) — sie müssen Fall für Fall gleich sein.
 */
describe('continuousWorkCases = backend/tests/continuous_work_cases.py', () => {
  it('gleiche IDs, Einträge und Ergebnisse', () => {
    const py = readFileSync(resolve(__dirname, '../../../backend/tests/continuous_work_cases.py'), 'utf8');
    const backend = [...py.matchAll(/CCase\("(\w+)", \((.*)\), (None|"[^"]*")\),/g)].map((m) => ({
      id: m[1],
      blocks: [...m[2].matchAll(/\("(\d\d:\d\d)", "(\d\d:\d\d)", (\d+), \(([\d, ]*)\)\)/g)].map((b) => [
        b[1], b[2], Number(b[3]), b[4].split(',').map((x) => x.trim()).filter(Boolean).map(Number),
      ]),
      run: m[3] === 'None' ? null : m[3].slice(1, -1),
    }));
    expect(backend.length).toBeGreaterThan(10);
    expect(C_CASES).toEqual(backend);
  });
});
