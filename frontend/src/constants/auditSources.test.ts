import { describe, it, expect } from 'vitest';
import { AUDIT_SOURCE_LABELS } from './auditSources';

describe('AUDIT_SOURCE_LABELS (Spec 2026-10-08, 10.3)', () => {
  it('kennt Neukappung und Anerkennen', () => {
    expect(AUDIT_SOURCE_LABELS.wh_reclamp).toBe('Neukappung (Arbeitszeit-Änderung)');
    expect(AUDIT_SOURCE_LABELS.credit_override).toBe('Anrechnung anerkannt');
  });

  it('behält die bisherigen Labels', () => {
    expect(AUDIT_SOURCE_LABELS.wh_change).toBe('Stundenänderung');
    expect(AUDIT_SOURCE_LABELS.break_waiver).toBe('Pausen-Verzicht');
  });

  // Gesamtreview 1.20: `manual` schreibt seit dem Protokoll der Zeiterfassung
  // auch jede Selbsterfassung (Mitarbeitende am selben Tag) — „Admin" neben
  // „Geändert von: <Mitarbeiterin>" widerspräche sich im §16-Nachweis.
  it('nennt `manual` neutral „Manuell" statt „Admin"', () => {
    expect(AUDIT_SOURCE_LABELS.manual).toBe('Manuell');
    expect(Object.values(AUDIT_SOURCE_LABELS)).not.toContain('Admin');
  });

  // Jedes Ausstempeln und jedes automatische Schließen schreibt eine Zeile;
  // bisher stand dort der Rohwert.
  it('kennt Ausstempeln und automatisches Schließen', () => {
    expect(AUDIT_SOURCE_LABELS.clock_out).toBe('Ausstempeln');
    expect(AUDIT_SOURCE_LABELS.auto_close).toBe('Automatisch geschlossen');
  });

  // A1-17: § 18 / Nachtarbeit / Beschäftigungsfenster aus der Benutzerverwaltung
  it('kennt die Benutzerverwaltung', () => {
    expect(AUDIT_SOURCE_LABELS.user_admin).toBe('Benutzerverwaltung');
  });

  // Doku-Prüfung 1.28.1: diese Quellen erschienen als technischer Schlüssel
  it.each([
    ['absence_creation', 'Abwesenheit gebucht'],
    ['absence_request_approval', 'Abwesenheitsantrag genehmigt'],
    ['vacation_request_edit', 'Abwesenheitsantrag bearbeitet'],
    ['vacation_refund', 'Urlaub zurückerstattet'],
    ['company_closure', 'Betriebsferien'],
    ['self_service', 'Eigenes Profil'],
    ['self_data_export', 'Datenauskunft'],
    ['vacation_start', 'Urlaub vor dem Start'],
    ['max_hours_exception', 'Mehr als 10 Stunden begründet'],
  ])('kennt %s', (source, label) => {
    expect(AUDIT_SOURCE_LABELS[source]).toBe(label);
  });
});
