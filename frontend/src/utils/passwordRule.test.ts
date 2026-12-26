import { describe, expect, it } from 'vitest';
import { PASSWORD_RULE_HINT, passwordRuleError } from './passwordRule';

describe('passwordRuleError (Zwilling von app.core.password_policy)', () => {
  it('prüft Länge und Zeichenklassen in der Reihenfolge des Backends', () => {
    expect(passwordRuleError('Kurz1A')).toBe('Passwort muss mindestens 10 Zeichen lang sein');
    expect(passwordRuleError('ohnegrossbuchstaben1')).toBe('Passwort muss mindestens einen Großbuchstaben enthalten');
    expect(passwordRuleError('OHNEKLEINBUCHSTABEN1')).toBe('Passwort muss mindestens einen Kleinbuchstaben enthalten');
    expect(passwordRuleError('OhneZiffernHier')).toBe('Passwort muss mindestens eine Ziffer enthalten');
    expect(passwordRuleError('KorrektPferdBatterie9')).toBeNull();
  });

  it('nennt die serverseitige Liste im Hinweis', () => {
    expect(PASSWORD_RULE_HINT).toContain('keine gängigen Passwörter');
  });
});
