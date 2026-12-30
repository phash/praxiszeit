// Oberflächen-Labels der Protokollquellen (`time_entry_audit_logs.source`).
// Spec 2026-10-08 (10.3): `wh_reclamp` (Neukappung einer Arbeitszeit-Änderung,
// ab PR3) und `credit_override` („Anerkennen") ergänzt. Unbekannte Quellen
// zeigt die Seite roh an.
//
// Gesamtreview 1.20: `manual` heißt „Manuell", nicht mehr „Admin" — seit die
// Zeiterfassung Anlegen und Bearbeiten protokolliert, schreibt die Quelle auch
// jede Selbsterfassung von Mitarbeitenden; „Geändert von" nennt die handelnde
// Person. Den Quellwert selbst NIE umbenennen: er geht in `row_hash` (#121) ein
// und wird an mehreren Stellen gefiltert.
export const AUDIT_SOURCE_LABELS: Record<string, string> = {
  manual: 'Manuell',
  clock_out: 'Ausstempeln',
  auto_close: 'Automatisch geschlossen',
  change_request: 'Antrag',
  import: 'Import',
  dsgvo: 'DSGVO',
  break_waiver: 'Pausen-Verzicht',
  max_hours_exception: 'Mehr als 10 Stunden begründet',
  vacation_request_cancel: 'Urlaub storniert',
  license_startup: 'Lizenz',
  wh_change: 'Stundenänderung',
  wh_reclamp: 'Neukappung (Arbeitszeit-Änderung)',
  credit_override: 'Anrechnung anerkannt',
  // #537 (A2-5): Verwaltungsänderungen und Aufbewahrung
  carryover: 'Übertrag (manuell)',
  vacation_supplement: 'Urlaub ergänzt',
  vacation_start: 'Urlaub vor dem Start',
  overtime_payout: 'Stunden ausgezahlt',
  year_closing: 'Jahresabschluss',
  settings: 'Einstellungen',
  holidays: 'Feiertage',
  retention: 'Aufbewahrungsfrist',
  // A1-17: § 18, Nachtarbeit und Beschäftigungsfenster in der Benutzerverwaltung
  user_admin: 'Benutzerverwaltung',
  audit_key_change: 'Schlüsselwechsel',
  audit_reanchor: 'Kettenende',
  // Doku-Prüfung 1.28.1: bisher erschien hier der technische Schlüssel.
  absence_creation: 'Abwesenheit gebucht',
  absence_request_approval: 'Abwesenheitsantrag genehmigt',
  vacation_request_edit: 'Abwesenheitsantrag bearbeitet',
  vacation_refund: 'Urlaub zurückerstattet',
  company_closure: 'Betriebsferien',
  self_service: 'Eigenes Profil',
  self_data_export: 'Datenauskunft',
};
