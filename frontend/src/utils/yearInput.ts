// calc-10: Jahresfelder — geleert ergibt '' statt NaN. Abrufe und Exporte erst
// mit einem Jahr, das der Server annimmt (2000–2100).
export function yearInput(raw: string): number | '' {
  const n = parseInt(raw, 10);
  return Number.isNaN(n) ? '' : n;
}

export const isValidYear = (y: number | ''): y is number =>
  typeof y === 'number' && y >= 2000 && y <= 2100;
