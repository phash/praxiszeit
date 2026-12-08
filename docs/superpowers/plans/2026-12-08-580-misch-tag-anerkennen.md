# Plan #580 — Misch-Tag im Anerkennen-Dialog

Spec: `docs/superpowers/specs/2026-12-08-580-misch-tag-anerkennen-design.md`

1. Test zuerst: `recognizeSelection.test.ts` (`mixedDays`), `RecognizeEntriesList.test.tsx`
   (Kennzeichen + Zeilen, beide Fälle), `ShorteningChoice.test.tsx` (Kopfzeile mit Tagen).
2. `recognizeSelection.ts::mixedDays`, `workingHoursTexts.ts` (Texte, Kopfzeile),
   `RecognizeEntriesList.tsx` (Prop `creditReductions`), `WorkingHoursModal.tsx` (Reduktionen der
   Vorschau ohne Auswahl mit den Kandidaten speichern und durchreichen).
3. WorkingHoursModal-Test: Misch-Tag-Zeile erscheint, bleibt beim Anhaken stehen.
4. Handbuch `praxisleitung.ts` + `npm run handbuch:md`, Spickzettel + Mirror, CHANGELOG.
5. vitest, tsc, eslint, check-doc-sync; Review.
