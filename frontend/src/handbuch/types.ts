export type HandbookId = 'mitarbeitende' | 'praxisleitung' | 'so-rechnet';
/** `lars` gibt es nur mit den Zusatzdaten `wechsel` (Shot `ma-arbeitszeit-wechsel`). */
export type Persona = 'admin' | 'maria' | 'sarah' | 'thomas' | 'petra' | 'julia' | 'lars' | 'anon';
export type Inline = string;
export type LocatorSpec =
  | { role: string; name: string; exact?: boolean; within?: 'main' | 'dialog' | 'nav' }
  | { label: string; within?: 'main' | 'dialog' }
  | { text: string; within?: 'main' | 'dialog' }
  | { css: string };
export type PrepareStep =
  /** `fill.value` darf Datums-Platzhalter enthalten ({{stichtag}}, {{werktag-N}} …, siehe dates.ts). */
  | { goto: string } | { click: LocatorSpec } | { fill: LocatorSpec; value: string }
  | { monthBack: number } | { waitFor: LocatorSpec } | { scrollTo: LocatorSpec }
  /** Option einer Auswahlliste wählen (`value` = Beschriftung der Option). */
  | { select: LocatorSpec; value: string }
  /** Datei in ein Dateifeld legen (`file` relativ zur Repo-Wurzel, z. B. `e2e/test-data/…xls`). */
  | { upload: LocatorSpec; file: string };
/** `badge`: Lage des Nummernkreises (Ruling R18), Standard `left`. */
export interface MarkerDef { n: number; id: string; locator: LocatorSpec; badge?: 'left' | 'corner' | 'right' | 'top' }
export interface ShotDef {
  id: string; persona: Persona; viewport: 'desktop' | 'mobile'; route: string;
  prepare?: PrepareStep[]; crop?: 'full' | 'main' | 'dialog' | { around: string[]; pad: number } | { mainTo: string[]; pad: number };
  markers: MarkerDef[]; alt: string; settings?: Record<string, boolean | string | number>;
  /** Zusatzdaten nur für diesen Shot (#578): `aushilfe` = ausgeblendete Aushilfe Nina Krüger
   * (`run.sh aushilfe on`), `mindesturlaub` = Clara Vogt mit Hinweis „Mindesturlaub“
   * und für das Folgejahr ergänztem Urlaub (`run.sh mindesturlaub on`), `wechsel` = Lars Becker im
   * Wechsel über 2 Wochen mit einem Tag 6:15 h am Stück (`run.sh wechsel on`), `startjahr` = Hanna
   * Scholz und Jan Peters, mitten im Jahr angelegt und ohne Angabe zum Urlaub vor dem Start
   * (`run.sh startjahr on`; sonst stünde der Hinweis auf jedem Dashboard-Bild). Solche Shots laufen
   * zuletzt, vorher ist die Person entfernt — sonst zeigten Dashboard und Berichte das Banner
   * „1 ausgeblendete:r Mitarbeiter:in …“ bzw. die Person in jeder Liste. */
  fixture?: 'aushilfe' | 'mindesturlaub' | 'wechsel' | 'startjahr';
  /** Definiert, aber noch nicht aufgenommen: das Bild fehlt im Handbuch, bis `capture.ts` es ins
   * Manifest schreibt. Danach verlangt `validateHandbook`, dass die Zeile hier wieder wegfällt. */
  pending?: true;
}
export interface Step { n?: number; text: Inline }
export type Block =
  | { kind: 'task'; id: string; title: string; intro?: Inline; shot?: string; steps: Step[] }
  | { kind: 'tip'; tone: 'info' | 'warn'; text: Inline }
  | { kind: 'comic'; scene: string; text: Inline }
  | { kind: 'diagram'; diagram: string; caption: Inline }
  | { kind: 'table'; head: string[]; rows: Inline[][] }
  | { kind: 'prose'; text: Inline };
export interface Chapter { id: string; title: string; requires?: string; blocks: Block[] }
export interface Handbook { id: HandbookId; title: string; lead: Inline; chapters: Chapter[]; shots: ShotDef[] }
export interface ManifestShot {
  file: string; width: number; height: number; pxWidth: number; pxHeight: number;
  crop: { x: number; y: number; w: number; h: number };
  markers: Record<string, { x: number; y: number; w: number; h: number }>;
}
export type Manifest = Record<string, ManifestShot>;
export type BroschuereSection = 'stempeln' | 'uebersicht' | 'urlaub' | 'nachweise' | 'team';
/** Ein echter Screenshot der Broschüre (pzweb /broschuere): höchstens 3 Markierungen, keine Schritte. */
export interface BroschuereShot { section: BroschuereSection; shot: ShotDef; caption: Inline }
