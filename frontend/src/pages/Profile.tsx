import { useState, useRef } from 'react';
import { useAuthStore } from '../stores/authStore';
import { vacationDaysToday } from '../utils/contractToday';
import apiClient from '../api/client';
import { downloadBlob } from '../utils/downloadBlob';
import { Lock, Save, Palette, User as UserIcon, Download, ShieldCheck, ShieldOff, Smartphone, Copy, CheckCircle, Camera, Trash2, ChevronDown, ChevronUp } from 'lucide-react';
import { QRCodeSVG } from 'qrcode.react';
import PasswordInput from '../components/PasswordInput';
import MyQualificationsCard from '../components/MyQualificationsCard';
import MyWorkScheduleCard from '../components/MyWorkScheduleCard';
import { getErrorMessage } from '../utils/errorMessage';
import { useToast } from '../contexts/ToastContext';
import { PASTEL_COLORS, DEFAULT_CALENDAR_COLOR } from '../utils/calendarColors';
import { PASSWORD_RULE_HINT, passwordRuleError } from '../utils/passwordRule';

type FlashMessage = { type: 'success' | 'error'; text: string };
const flashClass = (m: FlashMessage) =>
  m.type === 'error' ? 'bg-red-50 border-red-200 text-red-700' : 'bg-green-50 border-green-200 text-green-700';

export default function Profile() {
  const toast = useToast();
  const { user, setUser, setTokens, impersonation } = useAuthStore();
  // auth-08: „Login als“ ist schreibgeschützt — Schreibsteuerelemente ausblenden statt 403 zu provozieren.
  const readOnly = !!impersonation;
  const [showPasswordForm, setShowPasswordForm] = useState(false);
  const [showProfileEdit, setShowProfileEdit] = useState(false);
  const [profileData, setProfileData] = useState({
    first_name: user?.first_name || '',
    last_name: user?.last_name || '',
    email: user?.email || '',
  });
  const [passwordData, setPasswordData] = useState({
    current_password: '',
    new_password: '',
    confirm_password: '',
  });
  const [selectedColor, setSelectedColor] = useState(user?.calendar_color || DEFAULT_CALENDAR_COLOR);
  const [error, setError] = useState('');
  // auth-03: Meldungen tragen ihre Art, damit Fehler nie im grünen Erfolgskasten stehen.
  const [colorMessage, setColorMessage] = useState<FlashMessage | null>(null);
  const [profileMessage, setProfileMessage] = useState<FlashMessage | null>(null);
  // Guards against double-submit on the password and profile forms.
  const [passwordSubmitting, setPasswordSubmitting] = useState(false);
  const [profileSubmitting, setProfileSubmitting] = useState(false);
  // auth-13: Doppelklick-Schutz der 2FA-Schritte (jedes /totp/setup erzeugt ein neues Secret).
  const [totpBusy, setTotpBusy] = useState(false);

  // F-019: TOTP 2FA state
  const [totpEnabled, setTotpEnabled] = useState(user?.totp_enabled ?? false);
  const [showTotpSetup, setShowTotpSetup] = useState(false);
  const [totpSetupData, setTotpSetupData] = useState<{ otpauth_uri: string; secret: string } | null>(null);
  // Security-Audit 2026-07-25 (F1): das Backend verlangt fuer /totp/setup das
  // aktuelle Passwort (symmetrisch zum Deaktivieren) — vorgeschalteter Schritt 0.
  const [showTotpPasswordPrompt, setShowTotpPasswordPrompt] = useState(false);
  const [totpSetupPassword, setTotpSetupPassword] = useState('');
  const [totpVerifyCode, setTotpVerifyCode] = useState('');
  const [showTotpDisable, setShowTotpDisable] = useState(false);
  const [totpDisablePassword, setTotpDisablePassword] = useState('');
  // Sicherheits-Review 2026-10: Abschalten verlangt zusaetzlich den aktuellen Code.
  const [totpDisableCode, setTotpDisableCode] = useState('');
  const [totpMessage, setTotpMessage] = useState('');
  const [totpError, setTotpError] = useState('');
  const [secretCopied, setSecretCopied] = useState(false);

  // DSGVO-Audit D-05: Akkordeon by-default offen — Self-Service-Export
  // muss nach Art. 12 Abs. 1 "leicht zugaenglich" sein, nicht hinter einem
  // eingeklappten Akkordeon versteckt.
  const [showExtendedSettings, setShowExtendedSettings] = useState(true);

  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > 512_000) {
      setProfileMessage({ type: 'error', text: 'Bild zu groß (max. 500 KB)' });
      return;
    }
    const formData = new FormData();
    formData.append('file', file);
    try {
      const response = await apiClient.put('/auth/profile-picture', formData, {
        headers: { 'Content-Type': undefined },
      });
      setUser(response.data);
      setProfileMessage({ type: 'success', text: 'Profilbild aktualisiert' });
      setTimeout(() => setProfileMessage(null), 4000);
    } catch (err: any) {
      setProfileMessage({ type: 'error', text: getErrorMessage(err, 'Fehler beim Hochladen') });
    }
    // Reset input so re-uploading the same file triggers onChange
    e.target.value = '';
  };

  const handleDeleteProfilePicture = async () => {
    try {
      const response = await apiClient.delete('/auth/profile-picture');
      setUser(response.data);
      setProfileMessage({ type: 'success', text: 'Profilbild entfernt' });
      setTimeout(() => setProfileMessage(null), 4000);
    } catch (err: any) {
      setProfileMessage({ type: 'error', text: getErrorMessage(err, 'Fehler beim Entfernen') });
    }
  };

  const handlePasswordChange = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');

    if (passwordData.new_password !== passwordData.confirm_password) {
      setError('Passwörter stimmen nicht überein');
      return;
    }

    const ruleError = passwordRuleError(passwordData.new_password);
    if (ruleError) {
      setError(ruleError);
      return;
    }

    if (passwordSubmitting) return;
    setPasswordSubmitting(true);
    try {
      const response = await apiClient.post('/auth/change-password', {
        current_password: passwordData.current_password,
        new_password: passwordData.new_password,
      });
      // Update stored token to keep the session valid after token_version bump
      if (response.data.access_token && user) {
        setTokens(response.data.access_token, user);
      }
      // auth-02: das Formular klappt zu — die Rückmeldung muss außerhalb davon erscheinen.
      toast.success('Passwort erfolgreich geändert');
      setPasswordData({ current_password: '', new_password: '', confirm_password: '' });
      setShowPasswordForm(false);
    } catch (err: any) {
      setError(getErrorMessage(err, 'Fehler beim Ändern des Passworts'));
    } finally {
      setPasswordSubmitting(false);
    }
  };

  const handleProfileUpdate = async (e: React.FormEvent) => {
    e.preventDefault();
    setProfileMessage(null);
    if (profileSubmitting) return;
    // auth-15: leere Pflichtnamen nicht still verwerfen (der Server behielte den alten Wert).
    if (!profileData.first_name.trim() || !profileData.last_name.trim()) {
      setProfileMessage({ type: 'error', text: 'Vorname und Nachname dürfen nicht leer sein.' });
      return;
    }
    setProfileSubmitting(true);
    try {
      const response = await apiClient.put('/auth/profile', {
        first_name: profileData.first_name.trim(),
        last_name: profileData.last_name.trim(),
        email: profileData.email,
      });
      setUser(response.data);
      setProfileMessage({ type: 'success', text: 'Daten erfolgreich aktualisiert' });
      setShowProfileEdit(false);
      setTimeout(() => setProfileMessage(null), 4000);
    } catch (err: any) {
      setProfileMessage({ type: 'error', text: getErrorMessage(err, 'Fehler beim Speichern') });
    } finally {
      setProfileSubmitting(false);
    }
  };

  const handleDataExport = async () => {
    // Issue #119: nutzt den vollstaendigen Art.-15-Endpoint (inkl. Vacation/
    // Change-Requests + Audit-Logs), der den frueheren Art.-20-Endpoint
    // /auth/me/export ergaenzt. Backend schreibt zusaetzlich einen
    // self_data_export-Audit-Log fuer Nachvollziehbarkeit.
    try {
      const response = await apiClient.get('/me/data-export', { responseType: 'blob' });
      const ts = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19);
      downloadBlob(response.data, `PraxisZeit_MeineDaten_${user?.username}_${ts}.json`, 'application/json');
      toast.success('Auskunfts-Export heruntergeladen');
    } catch (error: any) {
      toast.error(getErrorMessage(error, 'Fehler beim Datenexport'));
    }
  };

  const handleColorChange = async (color: string) => {
    const previousColor = selectedColor;
    setSelectedColor(color);
    setColorMessage(null);

    try {
      const response = await apiClient.put('/auth/calendar-color', {
        calendar_color: color,
      });
      setUser(response.data);
      setColorMessage({ type: 'success', text: 'Kalenderfarbe erfolgreich aktualisiert' });
      setTimeout(() => setColorMessage(null), 3000);
    } catch (err: any) {
      // auth-03: Auswahl zurücksetzen — die Anzeige darf nicht eine nie gespeicherte Farbe zeigen.
      setSelectedColor(previousColor);
      setColorMessage({ type: 'error', text: getErrorMessage(err, 'Fehler beim Speichern der Farbe') });
    }
  };

  // ── F-019: TOTP handlers ──────────────────────────────────────────────────

  const handleTotpSetup = async (e: React.FormEvent) => {
    e.preventDefault();
    if (totpBusy) return;
    setTotpError('');
    setTotpMessage('');
    setTotpBusy(true);
    try {
      const response = await apiClient.post('/auth/totp/setup', {
        password: totpSetupPassword,
      });
      setTotpSetupData(response.data);
      setShowTotpPasswordPrompt(false);
      setTotpSetupPassword('');
      setShowTotpSetup(true);
    } catch (err: any) {
      setTotpError(getErrorMessage(err, 'Fehler beim Starten der 2FA-Einrichtung'));
    } finally {
      setTotpBusy(false);
    }
  };

  const cancelTotpSetup = () => {
    setShowTotpPasswordPrompt(false);
    setShowTotpSetup(false);
    setTotpSetupPassword('');
    setTotpSetupData(null);
    setTotpVerifyCode('');
    setTotpError('');
  };

  const handleTotpVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    if (totpBusy) return;
    setTotpError('');
    setTotpBusy(true);
    try {
      const response = await apiClient.post('/auth/totp/verify', { code: totpVerifyCode });
      // Audit 2026-12 (R1-E1-04): das Einschalten beendet alle anderen Sitzungen
      // (token_version + 1) und liefert für diese ein frisches Access-Token mit.
      const { access_token: newToken, ...updatedUser } = response.data;
      if (newToken) {
        setTokens(newToken, updatedUser);
      } else {
        setUser(updatedUser);
      }
      setTotpEnabled(true);
      setShowTotpSetup(false);
      setTotpSetupData(null);
      setTotpVerifyCode('');
      setTotpMessage('2FA wurde erfolgreich aktiviert.');
      setTimeout(() => setTotpMessage(''), 5000);
    } catch (err: any) {
      setTotpError(getErrorMessage(err, 'Ungültiger Code. Bitte erneut versuchen.'));
      setTotpVerifyCode('');
    } finally {
      setTotpBusy(false);
    }
  };

  const handleTotpDisable = async (e: React.FormEvent) => {
    e.preventDefault();
    if (totpBusy) return;
    setTotpError('');
    setTotpBusy(true);
    try {
      const response = await apiClient.delete('/auth/totp/disable', {
        data: { password: totpDisablePassword, code: totpDisableCode },
      });
      // auth-01: das Backend hebt token_version an und liefert ein frisches Access-Token mit —
      // ohne dieses endet die eigene Sitzung beim nächsten Aufruf mit 401 und Abmeldung.
      const { access_token: newToken, ...updatedUser } = response.data;
      if (newToken) {
        setTokens(newToken, updatedUser);
      } else {
        setUser(updatedUser);
      }
      setTotpEnabled(false);
      setShowTotpDisable(false);
      setTotpDisablePassword('');
      setTotpDisableCode('');
      setTotpMessage('2FA wurde deaktiviert.');
      setTimeout(() => setTotpMessage(''), 5000);
    } catch (err: any) {
      setTotpError(getErrorMessage(err, 'Fehler beim Deaktivieren der 2FA'));
    } finally {
      setTotpBusy(false);
    }
  };

  const handleCopySecret = async () => {
    if (!totpSetupData?.secret) return;
    // auth-12: navigator.clipboard fehlt in unsicheren Kontexten (On-Prem per http://).
    try {
      if (!navigator.clipboard?.writeText) throw new Error('clipboard unavailable');
      await navigator.clipboard.writeText(totpSetupData.secret);
      setSecretCopied(true);
      setTimeout(() => setSecretCopied(false), 2000);
    } catch {
      toast.info('Kopieren ist hier nicht möglich. Bitte markieren Sie den Schlüssel und kopieren Sie ihn von Hand.');
    }
  };

  return (
    <div>
      <h1 className="text-3xl font-bold text-gray-900 mb-8">Profil</h1>

      {readOnly && (
        <div role="status" className="mb-6 px-4 py-3 rounded-lg text-sm border bg-amber-50 border-amber-200 text-amber-800">
          Sie sehen das Profil in der Mitarbeiteransicht („Login als“). Änderungen sind hier nicht möglich.
        </div>
      )}

      {/* User Info */}
      <div className="bg-white rounded-xl shadow-xs border border-gray-200 p-6 mb-6">
        {/* R1-C-01: „Bearbeiten“ bricht auf schmalen Handys unter den Namen um */}
        <div className="flex flex-wrap items-start justify-between gap-3 mb-6">
          <div className="flex items-center space-x-4 min-w-0">
            <div className={`relative group ${readOnly ? '' : 'cursor-pointer'}`} onClick={() => { if (!readOnly) fileInputRef.current?.click(); }}>
              {user?.profile_picture ? (
                <img src={user.profile_picture} className="w-20 h-20 rounded-full object-cover" alt="Profilbild" />
              ) : (
                <div className="w-20 h-20 rounded-full bg-primary text-white flex items-center justify-center text-2xl font-bold">
                  {user?.first_name?.[0]}{user?.last_name?.[0]}
                </div>
              )}
              {!readOnly && (
                <div className="absolute inset-0 rounded-full bg-black/40 flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity">
                  <Camera size={24} className="text-white" />
                </div>
              )}
              <input ref={fileInputRef} type="file" accept="image/jpeg,image/png" className="hidden" onChange={handleFileUpload} />
            </div>
            <div>
              <h2 className="text-2xl font-semibold text-gray-900">
                {user?.first_name} {user?.last_name}
              </h2>
              <p className="text-gray-600">{user?.username}</p>
              {user?.email && (
                <p className="text-gray-500 text-sm">{user.email}</p>
              )}
              {user?.profile_picture && !readOnly && (
                <button
                  onClick={handleDeleteProfilePicture}
                  className="flex items-center space-x-1 text-xs text-red-600 hover:text-red-700 mt-1"
                >
                  <Trash2 size={12} />
                  <span>Profilbild entfernen</span>
                </button>
              )}
            </div>
          </div>
          {!readOnly && <button
            onClick={() => {
              // auth-15: beim Öffnen frisch aus dem Konto füllen — verworfene Entwürfe nicht wiederbeleben.
              if (!showProfileEdit) {
                setProfileData({
                  first_name: user?.first_name || '',
                  last_name: user?.last_name || '',
                  email: user?.email || '',
                });
              }
              setShowProfileEdit(!showProfileEdit);
              setProfileMessage(null);
            }}
            className="flex items-center space-x-1 text-sm text-primary hover:text-primary-dark font-medium"
          >
            <UserIcon size={15} />
            <span>{showProfileEdit ? 'Abbrechen' : 'Bearbeiten'}</span>
          </button>}
        </div>

        {profileMessage && (
          <div role={profileMessage.type === 'error' ? 'alert' : 'status'} className={`mb-4 px-4 py-3 rounded-lg text-sm border ${flashClass(profileMessage)}`}>
            {profileMessage.text}
          </div>
        )}

        {showProfileEdit ? (
          <form onSubmit={handleProfileUpdate} className="space-y-4 mb-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label htmlFor="profile-first-name" className="block text-sm font-medium text-gray-700 mb-1">Vorname</label>
                <input
                  id="profile-first-name"
                  type="text"
                  value={profileData.first_name}
                  onChange={e => setProfileData(p => ({ ...p, first_name: e.target.value }))}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
                />
              </div>
              <div>
                <label htmlFor="profile-last-name" className="block text-sm font-medium text-gray-700 mb-1">Nachname</label>
                <input
                  id="profile-last-name"
                  type="text"
                  value={profileData.last_name}
                  onChange={e => setProfileData(p => ({ ...p, last_name: e.target.value }))}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
                />
              </div>
              <div className="md:col-span-2">
                <label htmlFor="profile-email" className="block text-sm font-medium text-gray-700 mb-1">E-Mail (optional)</label>
                <input
                  id="profile-email"
                  // R4-F-01: kein type="email" (Umlaut-Adressen sperrten das Formular), Prüfung macht der Server.
                  type="text"
                  inputMode="email"
                  autoComplete="email"
                  spellCheck={false}
                  value={profileData.email}
                  onChange={e => setProfileData(p => ({ ...p, email: e.target.value }))}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
                  placeholder="beispiel@praxis.de"
                />
              </div>
            </div>
            <button
              type="submit"
              disabled={profileSubmitting}
              className="flex items-center space-x-2 bg-primary hover:bg-primary-dark text-white px-4 py-2 rounded-lg transition text-sm disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <Save size={16} />
              <span>Speichern</span>
            </button>
          </form>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* Keine „Wochenstunden" hier (Review Task 10): `user.weekly_hours` ist die
                User-Zeile, die eine zukunftsdatierte Änderung erst beim nächsten
                Schreibvorgang nachzieht (kein Scheduler, Spec 9.8). Den heute gültigen
                Wert zeigt datumsaufgelöst die Karte „Meine Arbeitszeit". */}
            <div>
              <label className="text-sm font-medium text-gray-500">Rolle</label>
              <p className="text-gray-900 mt-1">
                {user?.role === 'admin' ? 'Administrator' : 'Mitarbeiter:in'}
              </p>
            </div>
            <div>
              <label className="text-sm font-medium text-gray-500">Urlaubstage</label>
              <p className="text-gray-900 mt-1">{vacationDaysToday(user)} Tage</p>
            </div>
            <div>
              <label className="text-sm font-medium text-gray-500">Status</label>
              <p className="text-gray-900 mt-1">
                {user?.is_active ? (
                  <span className="text-green-700">Aktiv</span>
                ) : (
                  <span className="text-red-600">Inaktiv</span>
                )}
              </p>
            </div>
          </div>
        )}
      </div>

      {/* Password Change */}
      <div className="bg-white rounded-xl shadow-xs border border-gray-200 p-6">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-semibold flex items-center space-x-2">
            <Lock size={20} />
            <span>Passwort ändern</span>
          </h3>
          {!showPasswordForm && !readOnly && (
            <button
              onClick={() => setShowPasswordForm(true)}
              className="text-primary hover:text-primary-dark text-sm font-medium"
            >
              Ändern
            </button>
          )}
        </div>

        {showPasswordForm && (
          <form onSubmit={handlePasswordChange} className="space-y-4">
            {error && (
              <div id="pw-error" role="alert" className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-lg text-sm">
                {error}
              </div>
            )}

            <div>
              <label htmlFor="pw-current" className="block text-sm font-medium text-gray-700 mb-1">
                Aktuelles Passwort
              </label>
              <PasswordInput
                id="pw-current"
                value={passwordData.current_password}
                onChange={(e) =>
                  setPasswordData({ ...passwordData, current_password: e.target.value })
                }
                required
                className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
              />
            </div>

            <div>
              <label htmlFor="pw-new" className="block text-sm font-medium text-gray-700 mb-1">Neues Passwort</label>
              <PasswordInput
                id="pw-new"
                aria-describedby={error ? 'pw-new-hint pw-error' : 'pw-new-hint'}
                value={passwordData.new_password}
                onChange={(e) => setPasswordData({ ...passwordData, new_password: e.target.value })}
                required
                className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
              />
              <p id="pw-new-hint" className="text-xs text-gray-500 mt-1">
                {PASSWORD_RULE_HINT}
              </p>
            </div>

            <div>
              <label htmlFor="pw-confirm" className="block text-sm font-medium text-gray-700 mb-1">
                Passwort bestätigen
              </label>
              <PasswordInput
                id="pw-confirm"
                value={passwordData.confirm_password}
                onChange={(e) =>
                  setPasswordData({ ...passwordData, confirm_password: e.target.value })
                }
                required
                className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
              />
            </div>

            <div className="flex space-x-3">
              <button
                type="submit"
                disabled={passwordSubmitting}
                className="flex-1 bg-primary hover:bg-primary-dark text-white px-4 py-2 rounded-lg flex items-center justify-center space-x-2 transition disabled:opacity-50 disabled:cursor-not-allowed"
              >
                <Save size={18} />
                <span>Speichern</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  setShowPasswordForm(false);
                  setPasswordData({ current_password: '', new_password: '', confirm_password: '' });
                  setError('');
                }}
                className="flex-1 bg-gray-200 hover:bg-gray-300 text-gray-700 px-4 py-2 rounded-lg transition"
              >
                Abbrechen
              </button>
            </div>
          </form>
        )}

        {!showPasswordForm && (
          <p className="text-sm text-gray-500">
            {PASSWORD_RULE_HINT}
          </p>
        )}
      </div>

      {/* Spec 2026-10-08, 14 / E67: Meine Arbeitszeit (heute gültige Blöcke + Verlauf);
          #305 M2d: Meine Einweisungen (nur wenn Schichtplanung aktiv) */}
      <div className="mt-6 space-y-6">
        <MyWorkScheduleCard />
        <MyQualificationsCard />
      </div>

      {/* Weitere Einstellungen */}
      <div className="bg-white rounded-xl shadow-xs border border-gray-200 overflow-hidden mt-6">
        <button
          onClick={() => setShowExtendedSettings(s => !s)}
          className="w-full flex items-center justify-between px-6 py-4 text-left hover:bg-gray-50 transition-colors"
          aria-expanded={showExtendedSettings}
        >
          <span className="font-medium text-gray-800">Weitere Einstellungen</span>
          {showExtendedSettings
            ? <ChevronUp size={18} className="text-gray-500" />
            : <ChevronDown size={18} className="text-gray-500" />
          }
        </button>
        {showExtendedSettings && (
          <div className="border-t border-gray-200 divide-y divide-gray-100">

            {/* F-019: Zwei-Faktor-Authentifizierung */}
            <div className="p-6">
              <div className="flex items-center space-x-2 mb-1">
                <Smartphone size={20} />
                <h3 className="text-lg font-semibold">Zwei-Faktor-Authentifizierung (2FA)</h3>
              </div>
              <p className="text-sm text-gray-600 mb-4">
                Schützen Sie Ihr Konto mit einem zusätzlichen Einmal-Code aus einer Authenticator-App (z. B. Google Authenticator, Authy).
              </p>

              {totpMessage && (
                <div role="status" className="bg-green-50 border border-green-200 text-green-700 px-4 py-3 rounded-lg text-sm mb-4 flex items-center gap-2">
                  <CheckCircle size={16} aria-hidden="true" />
                  {totpMessage}
                </div>
              )}
              {totpError && (
                <div role="alert" className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-lg text-sm mb-4">
                  {totpError}
                </div>
              )}

              {/* Status badge */}
              <div className="flex items-center justify-between mb-4">
                <div className="flex items-center gap-2">
                  {totpEnabled ? (
                    <>
                      <ShieldCheck size={18} className="text-green-700" />
                      <span className="text-sm font-medium text-green-700 bg-green-50 px-2 py-0.5 rounded-full border border-green-200">
                        Aktiviert
                      </span>
                    </>
                  ) : (
                    <>
                      <ShieldOff size={18} className="text-gray-400" />
                      <span className="text-sm font-medium text-gray-500 bg-gray-50 px-2 py-0.5 rounded-full border border-gray-200">
                        Deaktiviert
                      </span>
                    </>
                  )}
                </div>

                {!readOnly && !totpEnabled && !showTotpSetup && !showTotpPasswordPrompt && (
                  <button
                    onClick={() => { setShowTotpPasswordPrompt(true); setTotpError(''); setTotpMessage(''); }}
                    className="flex items-center gap-1.5 bg-primary hover:bg-primary-dark text-white px-4 py-2 rounded-lg transition text-sm font-medium"
                  >
                    <ShieldCheck size={15} />
                    2FA aktivieren
                  </button>
                )}
                {!readOnly && totpEnabled && !showTotpDisable && (
                  <button
                    onClick={() => { setShowTotpDisable(true); setTotpError(''); }}
                    className="flex items-center gap-1.5 bg-red-50 hover:bg-red-100 text-red-700 px-4 py-2 rounded-lg transition text-sm font-medium border border-red-200"
                  >
                    <ShieldOff size={15} />
                    2FA deaktivieren
                  </button>
                )}
              </div>

              {/* Schritt 0: Passwort bestätigen (Security-Audit F1) */}
              {showTotpPasswordPrompt && (
                <div className="border border-blue-200 bg-blue-50 rounded-xl p-5 space-y-3">
                  <p className="text-sm font-medium text-blue-800">
                    Bitte bestätigen Sie Ihr Passwort, um 2FA einzurichten:
                  </p>
                  <form onSubmit={handleTotpSetup} className="space-y-3">
                    <PasswordInput
                      value={totpSetupPassword}
                      onChange={(e) => setTotpSetupPassword(e.target.value)}
                      required
                      autoFocus
                      placeholder="Ihr aktuelles Passwort"
                      className="w-full px-3 py-2 border border-blue-300 rounded-lg focus:ring-2 focus:ring-primary"
                    />
                    <div className="flex gap-3">
                      <button
                        type="submit"
                        disabled={!totpSetupPassword || totpBusy}
                        className="flex-1 bg-primary hover:bg-primary-dark text-white px-4 py-2 rounded-lg transition text-sm font-medium disabled:opacity-50 disabled:cursor-not-allowed"
                      >
                        Weiter
                      </button>
                      <button
                        type="button"
                        onClick={cancelTotpSetup}
                        className="flex-1 bg-white border border-gray-300 text-gray-700 px-4 py-2 rounded-lg transition text-sm hover:bg-gray-50"
                      >
                        Abbrechen
                      </button>
                    </div>
                  </form>
                </div>
              )}

              {/* Setup wizard */}
              {showTotpSetup && totpSetupData && (
                <div className="border border-blue-200 bg-blue-50 rounded-xl p-5 space-y-4">
                  <p className="text-sm font-medium text-blue-800">
                    Schritt 1: Scannen Sie den QR-Code mit Ihrer Authenticator-App
                  </p>
                  <div className="flex justify-center">
                    <div className="bg-white p-3 rounded-lg shadow-xs inline-block">
                      <QRCodeSVG value={totpSetupData.otpauth_uri} size={180} title="QR-Code für die Authenticator-App" />
                    </div>
                  </div>
                  <div>
                    <p className="text-xs font-medium text-blue-700 mb-1">
                      Oder tragen Sie den Schlüssel manuell ein:
                    </p>
                    <div className="flex items-center gap-2">
                      <code className="flex-1 text-xs bg-white border border-blue-200 rounded-sm px-3 py-2 font-mono tracking-wider break-all">
                        {totpSetupData.secret}
                      </code>
                      <button
                        type="button"
                        onClick={handleCopySecret}
                        className="shrink-0 p-2 bg-white border border-blue-200 rounded-lg hover:bg-blue-50 transition"
                        title="Kopieren"
                      >
                        {secretCopied ? <CheckCircle size={16} className="text-green-700" /> : <Copy size={16} className="text-blue-600" />}
                      </button>
                    </div>
                  </div>

                  <form onSubmit={handleTotpVerify} className="space-y-3 pt-2 border-t border-blue-200">
                    <p className="text-sm font-medium text-blue-800">
                      Schritt 2: Geben Sie den 6-stelligen Code aus der App ein
                    </p>
                    <input
                      aria-label="Bestätigungscode aus der App"
                      type="text"
                      inputMode="numeric"
                      pattern="\d{6}"
                      maxLength={6}
                      value={totpVerifyCode}
                      onChange={(e) => setTotpVerifyCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                      required
                      autoFocus
                      className="w-full px-4 py-3 border border-blue-300 rounded-lg focus:ring-2 focus:ring-primary text-center text-xl tracking-widest font-mono"
                      placeholder="000000"
                    />
                    <div className="flex gap-3">
                      <button
                        type="submit"
                        disabled={totpVerifyCode.length !== 6 || totpBusy}
                        className="flex-1 bg-primary hover:bg-primary-dark text-white px-4 py-2 rounded-lg transition text-sm font-medium disabled:opacity-50 disabled:cursor-not-allowed"
                      >
                        Bestätigen & 2FA aktivieren
                      </button>
                      <button
                        type="button"
                        onClick={cancelTotpSetup}
                        className="flex-1 bg-white border border-gray-300 text-gray-700 px-4 py-2 rounded-lg transition text-sm hover:bg-gray-50"
                      >
                        Abbrechen
                      </button>
                    </div>
                  </form>
                </div>
              )}

              {/* Disable form */}
              {showTotpDisable && (
                <div className="border border-red-200 bg-red-50 rounded-xl p-5 space-y-3">
                  <p className="text-sm font-medium text-red-800">
                    Bitte bestätigen Sie Ihr Passwort und den aktuellen Code aus der Authenticator-App, um 2FA zu deaktivieren:
                  </p>
                  <form onSubmit={handleTotpDisable} className="space-y-3">
                    <PasswordInput
                      value={totpDisablePassword}
                      onChange={(e) => setTotpDisablePassword(e.target.value)}
                      required
                      placeholder="Ihr aktuelles Passwort"
                      className="w-full px-3 py-2 border border-red-300 rounded-lg focus:ring-2 focus:ring-red-400"
                    />
                    <input
                      type="text"
                      inputMode="numeric"
                      autoComplete="one-time-code"
                      pattern="\d{6}"
                      maxLength={6}
                      aria-label="2FA-Code"
                      value={totpDisableCode}
                      onChange={(e) => setTotpDisableCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                      required
                      placeholder="6-stelliger Code"
                      className="w-full px-3 py-2 border border-red-300 rounded-lg focus:ring-2 focus:ring-red-400 text-center tracking-widest font-mono"
                    />
                    <div className="flex gap-3">
                      <button
                        type="submit"
                        disabled={!totpDisablePassword || totpDisableCode.length !== 6 || totpBusy}
                        className="flex-1 bg-red-600 hover:bg-red-700 text-white px-4 py-2 rounded-lg transition text-sm font-medium disabled:opacity-50"
                      >
                        2FA deaktivieren
                      </button>
                      <button
                        type="button"
                        onClick={() => { setShowTotpDisable(false); setTotpDisablePassword(''); setTotpDisableCode(''); setTotpError(''); }}
                        className="flex-1 bg-white border border-gray-300 text-gray-700 px-4 py-2 rounded-lg transition text-sm hover:bg-gray-50"
                      >
                        Abbrechen
                      </button>
                    </div>
                  </form>
                </div>
              )}
            </div>

            {/* Calendar Color Selection */}
            <div className="p-6">
              <div className="flex items-center space-x-2 mb-4">
                <Palette size={20} />
                <h3 className="text-lg font-semibold">Kalenderfarbe</h3>
              </div>
              <p className="text-sm text-gray-600 mb-4">
                Wählen Sie eine Farbe für Ihre Einträge im Team-Kalender
              </p>

              {colorMessage && (
                <div role={colorMessage.type === 'error' ? 'alert' : 'status'} className={`px-4 py-3 rounded-lg text-sm mb-4 border ${flashClass(colorMessage)}`}>
                  {colorMessage.text}
                </div>
              )}

              {/* Color Preview */}
              <div className="flex items-center space-x-3 mb-4">
                <div
                  className="w-12 h-12 rounded-lg border-2 border-gray-300"
                  style={{ backgroundColor: selectedColor }}
                ></div>
                <div>
                  <p className="text-sm font-medium text-gray-700">Gewählte Farbe</p>
                  <p className="text-xs text-gray-500">{selectedColor}</p>
                </div>
              </div>

              {/* Color Palette */}
              {/* Bug-Tracker #3: gleiche feste Kachelgröße wie im Admin-Formular —
                  `w-full aspect-square` skalierte mit der Spaltenbreite und
                  überdeckte bei breitem Container/Zoom die Texte darum herum. */}
              <div className="flex flex-wrap gap-3 py-2">
                {PASTEL_COLORS.map((color) => (
                  <button
                    key={color.hex}
                    type="button"
                    onClick={() => handleColorChange(color.hex)}
                    disabled={readOnly}
                    aria-label={`Farbe ${color.name}`}
                    aria-pressed={selectedColor === color.hex}
                    className={`relative h-10 w-10 shrink-0 rounded-lg transition-all hover:scale-110 ${
                      selectedColor === color.hex
                        ? 'ring-4 ring-primary ring-offset-2 scale-110'
                        : 'hover:ring-2 hover:ring-gray-300'
                    }`}
                    style={{ backgroundColor: color.hex }}
                    title={color.name}
                  >
                    {selectedColor === color.hex && (
                      <div className="absolute inset-0 flex items-center justify-center">
                        <div className="w-4 h-4 bg-white rounded-full flex items-center justify-center">
                          <div className="w-2 h-2 bg-primary rounded-full"></div>
                        </div>
                      </div>
                    )}
                  </button>
                ))}
              </div>
            </div>

            {/* DSGVO: Datenauszug (Art. 15 + 20) */}
            <div className="p-6">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-lg font-semibold flex items-center space-x-2">
                    <Download size={20} />
                    <span>Meine Daten exportieren</span>
                  </h3>
                  <p className="text-sm text-gray-600 mt-1">
                    Laden Sie alle zu Ihrer Person gespeicherten Daten herunter — Stammdaten, Zeiteintr&auml;ge, Abwesenheiten, Urlaubs- und &Auml;nderungsantr&auml;ge sowie Audit-Protokolle (Art. 15 + 20 DSGVO).
                  </p>
                </div>
                <button
                  onClick={handleDataExport}
                  className="flex items-center space-x-2 bg-gray-100 hover:bg-gray-200 text-gray-700 px-4 py-2 rounded-lg transition text-sm font-medium"
                >
                  <Download size={16} />
                  <span>JSON herunterladen</span>
                </button>
              </div>
            </div>

          </div>
        )}
      </div>
    </div>
  );
}
