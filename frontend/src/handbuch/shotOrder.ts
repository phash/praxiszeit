import type { ShotDef } from './types';

/**
 * Reihenfolge der Aufnahme (e2e/handbuch/capture.ts, Ruling R36).
 *
 * Jede Einstellungsaenderung eines Shots (`settings`) und jede Seite mit Seiteneffekt
 * schreibt Zeilen ins Aenderungsprotokoll bzw. in die Konto-Vorgaenge. Shots, die genau
 * dieses Protokoll zeigen (Route /admin/audit-log), laufen deshalb VOR allen anderen,
 * sonst haengt ihr Bild davon ab, welche Shots vorher gelaufen sind (ein `--only`-Lauf
 * sah 2 Zeilen, der volle Lauf mehr). Sonst bleibt die Reihenfolge der Inhalte.
 */
export function readsAuditLog(def: ShotDef): boolean {
  return def.route.split(/[?#]/)[0].startsWith('/admin/audit-log');
}

/**
 * #578: Shots mit Zusatzdaten (`fixture`) laufen ganz zuletzt — die Aufnahme legt die Daten
 * erst davor an (`capture.ts`), alle anderen Bilder entstehen ohne sie. Shots derselben
 * Zusatzdaten stehen zusammen (Reihenfolge des ersten Auftretens), damit immer nur eine
 * Gruppe angelegt ist.
 */
export function orderShots(defs: readonly ShotDef[]): ShotDef[] {
  const plain = defs.filter((d) => !d.fixture);
  return [
    ...plain.filter(readsAuditLog),
    ...plain.filter((d) => !readsAuditLog(d)),
    ...[...new Set(defs.map((d) => d.fixture).filter(Boolean))].flatMap((f) => defs.filter((d) => d.fixture === f)),
  ];
}
