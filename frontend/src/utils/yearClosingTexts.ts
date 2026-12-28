/** Wählbare Jahre im Dialog „Jahresabschluss erstellen": laufendes Jahr und die
 * fünf davor. Künftige Jahre lehnt der Server ab. */
export function yearClosingYears(currentYear: number): { year: number; label: string }[] {
  return Array.from({ length: 6 }, (_, i) => currentYear - i).map((year) => ({
    year,
    label: year === currentYear ? `${year} (laufendes Jahr, noch nicht zu Ende)` : `${year}`,
  }));
}

/** Text des Dialogs „Jahresabschluss erstellen“ zum gewählten Jahr (calc-01, R35). */
export function yearClosingMessage({
  year, is_open_year: isOpenYear, manual_carryover_count: manualCount, closing_carryover_count: closingCount,
}: {
  year: number;
  is_open_year: boolean;
  manual_carryover_count: number;
  closing_carryover_count: number;
}): string {
  const next = year + 1;
  const parts: string[] = [];
  if (isOpenYear) {
    parts.push(
      `Achtung: ${year} ist noch nicht zu Ende. Das Soll der verbleibenden Monate wird ohne Ist als Überstunden-Saldo eingefroren, und der Resturlaub ist noch nicht endgültig.`,
    );
  }
  parts.push(
    `Überstunden-Saldo und Resturlaub aller aktiven Mitarbeiter werden zum 31.12.${year} berechnet und als Übernahme in ${next} gespeichert.`,
  );
  if (closingCount > 0) {
    parts.push(
      `Für ${year} gibt es schon einen Jahresabschluss (${closingCount} ${closingCount === 1 ? 'Übernahme' : 'Übernahmen'}). Der neue ersetzt ihn vollständig. Übernahmen, die vor Version 1.12.3 von Hand eingetragen wurden, zählen hier mit.`,
    );
  }
  if (manualCount > 0) {
    parts.push(
      manualCount === 1
        ? `Für ${next} ist 1 Übernahme von Hand eingetragen; bei aktiven Mitarbeitern wird sie überschrieben.`
        : `Für ${next} sind ${manualCount} Übernahmen von Hand eingetragen; bei aktiven Mitarbeitern werden sie überschrieben.`,
    );
  }
  return parts.join('\n\n');
}
