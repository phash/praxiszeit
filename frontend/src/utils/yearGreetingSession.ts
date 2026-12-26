/**
 * Stand dieser Seitenladung, je Konto. Modulweit statt Komponentenzustand: das
 * Layout wird je Route neu eingehängt — ein nur für die Sitzung geschlossener Gruß
 * (Speichern gescheitert) oder eine eben gelaufene Tour gälten sonst nach dem
 * nächsten Seitenwechsel nicht mehr. Erst ein Neuladen setzt beides zurück.
 */
export const closedThisLoad = new Set<string>();
export const tourThisLoad = new Set<string>();

/** Nur für Tests: Stand einer frischen Seitenladung. */
export function resetYearGreetingSession(): void {
  closedThisLoad.clear();
  tourThisLoad.clear();
}
