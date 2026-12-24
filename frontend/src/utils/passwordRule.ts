/**
 * Passwortregel im Frontend — Zwilling von `backend/app/core/password_policy.py`
 * (Audit 2026-12, R1-E1-02). Hier nur Länge und Zeichenklassen (sofortige
 * Rückmeldung im Formular); die Liste gängiger Passwörter und die Kontextwörter
 * (eigener Name, Benutzername, Praxisname) prüft allein der Server — dessen
 * 422-Text zeigt das Formular über `getErrorMessage` an.
 */
export const PASSWORD_MIN_LENGTH = 10;

export const PASSWORD_RULE_HINT =
  'Mind. 10 Zeichen, 1 Großbuchstabe, 1 Kleinbuchstabe, 1 Ziffer; keine gängigen Passwörter, keine Namen';

/** `null` = Länge und Zeichenklassen erfüllt (Wortlaut wie das Backend). */
export function passwordRuleError(password: string): string | null {
  if (password.length < PASSWORD_MIN_LENGTH) return `Passwort muss mindestens ${PASSWORD_MIN_LENGTH} Zeichen lang sein`;
  if (!/[A-Z]/.test(password)) return 'Passwort muss mindestens einen Großbuchstaben enthalten';
  if (!/[a-z]/.test(password)) return 'Passwort muss mindestens einen Kleinbuchstaben enthalten';
  if (!/[0-9]/.test(password)) return 'Passwort muss mindestens eine Ziffer enthalten';
  return null;
}
