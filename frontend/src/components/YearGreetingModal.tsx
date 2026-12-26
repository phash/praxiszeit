import { useCallback, useEffect, useId, useRef, useState } from 'react';
import { CheckCircle2, ChevronDown, Heart, X } from 'lucide-react';
import { useAuthStore } from '../stores/authStore';
import { useSystemStore } from '../stores/systemStore';
import { lockBodyScroll, unlockBodyScroll } from '../utils/bodyScrollLock';
import { saveReportFile } from '../utils/reportFile';
import { getErrorMessage } from '../utils/errorMessage';
import apiClient from '../api/client';
import {
  previewReport,
  sendReport,
  type FeedbackPreview,
  type FeedbackPreviewRequest,
  type FeedbackSendResult,
} from '../api/feedback';
import {
  DONATION_URL,
  HOMEPAGE_CONTACT_URL,
  HOMEPAGE_LABEL,
  YEAR_GREETING_NOTICE_KEY,
  isYearGreetingActive,
  isYearGreetingNewYear,
} from '../constants/notices';
import DialogFocusTrap from './DialogFocusTrap';
import { closedThisLoad, tourThisLoad } from '../utils/yearGreetingSession';

/** Titel der Meldung beim Meldeserver (der Text kommt aus dem Formular). */
const FEEDBACK_TITLE = 'Feedback zum ersten Jahr';
/** Wie `USER_TEXT_MAX` in backend/app/services/report_payload.py. */
const FEEDBACK_MAX = 4000;

type Step = 'form' | 'done' | 'failed';


const sameRequest = (a: FeedbackPreviewRequest | null, b: FeedbackPreviewRequest) =>
  a !== null && JSON.stringify(a) === JSON.stringify(b);

const focusRing =
  'focus-visible:outline-2 focus-visible:outline-solid focus-visible:outline-offset-2 focus-visible:outline-primary';
const inputClass =
  'w-full px-3 py-2 border border-gray-300 rounded-lg bg-white text-gray-900 focus:ring-2 focus:ring-primary focus:border-primary';
const primaryButton = `inline-flex items-center justify-center min-h-10 px-5 py-2 rounded-lg bg-primary hover:bg-primary-dark text-white text-sm font-medium transition-colors disabled:opacity-60 disabled:cursor-not-allowed ${focusRing}`;
const secondaryButton = `inline-flex items-center justify-center min-h-10 px-4 py-2 rounded-lg bg-gray-100 hover:bg-gray-200 text-gray-800 text-sm font-medium transition-colors disabled:opacity-60 disabled:cursor-not-allowed ${focusRing}`;

/** Abreißkalender mit einer „1“ — das eine Bildmotiv des Fensters. */
function CalendarOne() {
  return (
    <svg viewBox="0 0 56 60" className="w-12 h-13 sm:w-14 sm:h-15 shrink-0" aria-hidden="true" focusable="false">
      <rect x="2" y="7" width="52" height="51" rx="9" className="fill-white stroke-primary" strokeWidth="2.5" />
      <path d="M2 16a9 9 0 0 1 9-9h34a9 9 0 0 1 9 9v5H2z" className="fill-primary" />
      <rect x="14" y="2" width="5" height="11" rx="2.5" className="fill-primary-dark" />
      <rect x="37" y="2" width="5" height="11" rx="2.5" className="fill-primary-dark" />
      <text x="28" y="50" textAnchor="middle" className="fill-text-primary" fontSize="27" fontWeight="700">1</text>
    </svg>
  );
}

/**
 * Jahresgruß (einmalig je Verwaltungskonto, Migration 082).
 *
 * Sichtbar nur für Rolle Admin, nie unter „Login als“, erst wenn `/auth/me`
 * (`last_seen_notice`, wird nie im Browser gespeichert) und `/system/info`
 * geladen sind, nie zusammen mit der Willkommens-Tour (war die Tour in dieser
 * Sitzung offen, erscheint der Gruß erst beim nächsten Laden) und nur bis
 * `YEAR_GREETING_LAST_DAY`. Schließen markiert ihn serverseitig als gesehen
 * (`POST /auth/notice/seen`); scheitert das, bleibt er für diese Sitzung zu.
 *
 * Senden über den vorhandenen Meldeweg (#557): gesendet wird genau die Vorschau
 * von `/feedback/preview`, ohne Protokollauszug, nur nach Klick auf „Feedback senden“.
 */
function buildRequestFor(text: string, email: string): FeedbackPreviewRequest {
  const req: FeedbackPreviewRequest = { kind: 'feedback', title: FEEDBACK_TITLE, text: text.trim() };
  const mail = email.trim();
  if (mail) req.contact_email = mail;
  return req;
}

export default function YearGreetingModal() {
  const { user, setUser, impersonation } = useAuthStore();
  const onboardingEnabled = useSystemStore((s) => s.info?.onboarding_enabled !== false);
  const systemLoaded = useSystemStore((s) => s.isLoaded);

  const [closed, setClosed] = useState(() => !!user && closedThisLoad.has(user.id));
  const [confirmDiscard, setConfirmDiscard] = useState(false);

  const [text, setText] = useState('');
  const [email, setEmail] = useState('');
  const [step, setStep] = useState<Step>('form');
  const [busy, setBusy] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);
  const [result, setResult] = useState<FeedbackSendResult | null>(null);

  const [preview, setPreview] = useState<FeedbackPreview | null>(null);
  const [previewRequest, setPreviewRequest] = useState<FeedbackPreviewRequest | null>(null);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);
  // Doppelklick-Schutz: `busy` greift erst nach dem nächsten Rendern, die Ref sofort.
  const inFlight = useRef(false);
  const dialogRef = useRef<HTMLDivElement>(null);

  const titleId = useId();
  const previewId = useId();

  // Läuft (oder lief) in dieser Sitzung die Willkommens-Tour, wartet der Gruß bis zum
  // nächsten Laden — nie zwei Fenster nacheinander.
  const tourPending =
    !!user && !impersonation && user.onboarding_completed_at === null && onboardingEnabled && systemLoaded;
  if (tourPending && user) tourThisLoad.add(user.id);

  const show =
    !!user &&
    user.role === 'admin' &&
    !impersonation &&
    !closed &&
    !closedThisLoad.has(user.id) &&
    systemLoaded &&
    user.last_seen_notice !== undefined &&
    user.last_seen_notice !== YEAR_GREETING_NOTICE_KEY &&
    !tourPending &&
    !tourThisLoad.has(user.id) &&
    isYearGreetingActive(new Date());

  const hasUnsentText = text.trim().length > 0 && step !== 'done';

  const close = useCallback(async () => {
    // sofort ausblenden; scheitert das Speichern, gilt es bis zum nächsten Laden
    const id = useAuthStore.getState().user?.id;
    if (id) closedThisLoad.add(id);
    setClosed(true);
    try {
      const resp = await apiClient.post('/auth/notice/seen', { key: YEAR_GREETING_NOTICE_KEY });
      const current = useAuthStore.getState().user;
      if (current) setUser({ ...current, ...resp.data });
    } catch {
      // Best-effort wie die Willkommens-Tour: beim nächsten Laden erneuter Versuch.
    }
  }, [setUser]);

  /** Schließen-Wunsch (Knopf, X, Escape): mit ungesendetem Text erst nachfragen. */
  const requestClose = useCallback(() => {
    if (inFlight.current) return;
    if (hasUnsentText) {
      setConfirmDiscard(true);
      return;
    }
    void close();
  }, [hasUnsentText, close]);

  useEffect(() => {
    if (!show) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      if (confirmDiscard) setConfirmDiscard(false);
      else requestClose();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [show, confirmDiscard, requestClose]);

  useEffect(() => {
    if (!show) return;
    lockBodyScroll();
    return () => unlockBodyScroll();
  }, [show]);

  if (!show) return null;

  const isNewYear = isYearGreetingNewYear(new Date());

  const buildRequest = (): FeedbackPreviewRequest => buildRequestFor(text, email);

  /** Vorschau des aktuellen Texts — wiederverwendet, solange sich nichts geändert hat. */
  const ensurePreview = async (req: FeedbackPreviewRequest): Promise<FeedbackPreview> => {
    if (preview && sameRequest(previewRequest, req)) return preview;
    const p = await previewReport(req);
    setPreview(p);
    setPreviewRequest(req);
    return p;
  };

  const loadPreview = async () => {
    const req = buildRequest();
    if (!req.text || inFlight.current || sameRequest(previewRequest, req)) return;
    setPreviewLoading(true);
    setPreviewError(null);
    try {
      await ensurePreview(req);
    } catch (error: unknown) {
      setPreviewError(getErrorMessage(error, 'Die Vorschau konnte nicht erstellt werden.'));
    } finally {
      setPreviewLoading(false);
    }
  };

  const togglePreview = () => {
    const next = !previewOpen;
    setPreviewOpen(next);
    if (next) void loadPreview();
  };

  const handleSend = async () => {
    if (inFlight.current || text.trim().length === 0) return;
    const req = buildRequest();
    inFlight.current = true;
    setBusy(true);
    setSendError(null);
    setConfirmDiscard(false);
    try {
      const p = await ensurePreview(req);
      const r = await sendReport(p, req);
      setResult(r);
      setStep('done');
    } catch (error: unknown) {
      setSendError(getErrorMessage(error, 'Das Feedback konnte nicht gesendet werden.'));
      setStep('failed');
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  };

  // Prüferfund: „Als Datei speichern" nur mit einer Vorschau des AKTUELLEN Texts.
  const previewIsCurrent = !!preview && sameRequest(previewRequest, buildRequest());
  const fieldEntries = preview
    ? Object.entries(preview.fields)
        .filter(([k]) => k !== 'title' && k !== 'description' && !/credential|license/i.test(k))
        .sort(([a], [b]) => a.localeCompare(b))
    : [];

  return (
    <div className="fixed inset-0 z-[60] flex items-end sm:items-center justify-center sm:p-4">
      <div
        data-testid="year-greeting-backdrop"
        className="absolute inset-0 bg-black/40"
        aria-hidden="true"
        onClick={(e) => {
          // Nur ein einfacher Klick (ConfirmDialog-Muster) und nie mit eingetipptem Text.
          if (e.detail <= 1 && !hasUnsentText && !inFlight.current) void close();
        }}
      />

      <DialogFocusTrap
        focusTrapOptions={{
          escapeDeactivates: false,
          allowOutsideClick: true,
          // Anfangsfokus auf das Fenster selbst (Screenreader liest Überschrift und
          // Inhalt vor, kein sofortiger Fokusrahmen am X); Tab führt dann hinein.
          initialFocus: () => dialogRef.current ?? false,
          setReturnFocus: () => document.getElementById('main-content') ?? false,
        }}
      >
        <div
          ref={dialogRef}
          role="dialog"
          aria-modal="true"
          aria-labelledby={titleId}
          className="relative z-10 w-full sm:max-w-xl bg-white shadow-elevated flex flex-col max-h-[100dvh] sm:max-h-[92vh] rounded-t-2xl sm:rounded-2xl overflow-hidden"
        >
            <button
              type="button"
              onClick={requestClose}
              aria-label="Jahresgruß schließen"
              className={`absolute top-3 right-3 z-10 inline-flex items-center justify-center min-w-10 min-h-10 rounded-lg text-gray-600 bg-white/80 hover:text-gray-900 hover:bg-white transition-colors ${focusRing}`}
            >
              <X size={22} aria-hidden="true" />
            </button>
          {/* Kopf scrollt mit — bei niedriger Höhe (Handy quer) bleibt Platz für den Inhalt;
              X und „Schließen“ bleiben immer erreichbar. */}
          <div className="overflow-y-auto overscroll-contain">
          <div className="flex items-start gap-4 bg-primary-light px-5 sm:px-7 pt-6 pb-5 pr-16">
            <CalendarOne />
            <h2 id={titleId} className="text-lg sm:text-2xl font-semibold leading-snug text-text-primary text-balance">
              Ein Jahr PraxisZeit – danke, dass Sie dabei sind!
            </h2>
          </div>

          <div className="px-5 sm:px-7 py-5 space-y-4 text-[15px] leading-relaxed text-gray-700">
            <p>
              Hinter uns liegt ein tolles erstes Jahr mit PraxisZeit. Ich danke Ihnen herzlich fürs
              Ausprobieren und für Ihr Vertrauen im Praxisalltag.
            </p>
            <p>
              {isNewYear
                ? 'Der Jahreswechsel ist geschafft. Ich hoffe, dass die Auswertungen so für Sie passen.'
                : 'Jetzt gehen wir auf das Jahresende zu. Ich hoffe, dass die Auswertungen so für Sie passen.'}
            </p>
            <p className="text-text-primary font-medium">
              Über ein wenig Feedback würde ich mich sehr freuen: Was läuft gut? Was fehlt Ihnen?
            </p>

            {step === 'done' ? (
              <div role="status" className="flex items-start gap-3 rounded-xl border border-green-200 bg-green-50 p-4 text-gray-800">
                <CheckCircle2 size={22} className="text-success shrink-0 mt-0.5" aria-hidden="true" />
                <p>
                  Danke! Ihr Feedback ist angekommen.
                  {result?.ref && (
                    <>
                      {' '}Vorgangsnummer: <strong className="font-semibold text-text-primary">{result.ref}</strong>
                    </>
                  )}
                </p>
              </div>
            ) : (
              <div className="rounded-xl border border-gray-200 bg-background p-4 space-y-3">
                <div>
                  <label htmlFor={`${titleId}-text`} className="block text-sm font-medium text-gray-800 mb-1">
                    Ihr Feedback
                  </label>
                  <textarea
                    id={`${titleId}-text`}
                    value={text}
                    rows={5}
                    maxLength={FEEDBACK_MAX}
                    disabled={busy}
                    onChange={(e) => {
                      setText(e.target.value);
                      setConfirmDiscard(false);
                    }}
                    className={`${inputClass} resize-y min-h-28`}
                  />
                </div>
                <div>
                  <label htmlFor={`${titleId}-mail`} className="block text-sm font-medium text-gray-800 mb-1">
                    E-Mail für Rückfragen <span className="font-normal text-gray-600">(optional)</span>
                  </label>
                  <input
                    id={`${titleId}-mail`}
                    type="email"
                    inputMode="email"
                    autoComplete="email"
                    value={email}
                    maxLength={254}
                    disabled={busy}
                    onChange={(e) => setEmail(e.target.value)}
                    className={inputClass}
                  />
                </div>

                {step === 'failed' && (
                  <div role="alert" className="rounded-lg bg-red-50 border border-red-200 p-3 text-sm text-red-800">
                    <p className="font-semibold">Das Feedback wurde nicht gesendet.</p>
                    {sendError && <p className="mt-1">{sendError}</p>}
                    <p className="mt-1">
                      Ihr Text bleibt stehen. Sie können es erneut versuchen{previewIsCurrent ? ' oder ihn als Datei speichern' : ''}.
                    </p>
                  </div>
                )}

                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => void handleSend()}
                    disabled={busy || text.trim().length === 0}
                    className={primaryButton}
                  >
                    {busy ? 'Wird gesendet …' : step === 'failed' ? 'Erneut senden' : 'Feedback senden'}
                  </button>
                  {step === 'failed' && previewIsCurrent && preview && (
                    <button type="button" onClick={() => saveReportFile(preview)} className={secondaryButton}>
                      Als Datei speichern
                    </button>
                  )}
                </div>

                <p className="text-xs leading-relaxed text-gray-600">
                  Mit Ihrem Text gehen nur technische Angaben mit: PraxisZeit-Version, Betriebssystem und
                  Installationsart des Servers, der Zeitpunkt, eine zufällige Kennung dieser Installation und –
                  falls hinterlegt – die Lizenzkennung der Praxis. Kein Protokoll, keine Daten aus der
                  Zeiterfassung. Die Nachricht ist nicht öffentlich: Lesen können sie der Entwickler und das
                  Kundenkonto Ihrer Praxis im PraxisZeit-Portal. Bitte tragen
                  Sie keine Namen von Mitarbeitenden und keine Gesundheitsangaben ein.
                </p>
              </div>
            )}

            <div>
              <button
                type="button"
                onClick={togglePreview}
                aria-expanded={previewOpen}
                aria-controls={previewId}
                className={`inline-flex items-center gap-1.5 min-h-6 text-sm font-medium text-primary hover:text-primary-dark rounded-sm ${focusRing}`}
              >
                <ChevronDown
                  size={16}
                  aria-hidden="true"
                  className={`transition-transform motion-reduce:transition-none ${previewOpen ? 'rotate-180' : ''}`}
                />
                {step === 'done' ? 'Was wurde gesendet?' : 'Was wird gesendet?'}
              </button>
              {previewOpen && (
                <div id={previewId} className="mt-2 rounded-lg border border-gray-200 bg-white p-3 text-xs text-gray-700 space-y-2">
                  {!preview && !previewLoading && !previewError && (
                    <p>Tippen Sie zuerst Ihr Feedback ein – dann sehen Sie hier genau, was übertragen wird.</p>
                  )}
                  {previewLoading && <p>Vorschau wird erstellt …</p>}
                  {previewError && <p className="text-red-700">{previewError}</p>}
                  {preview && (
                    <div data-testid="year-greeting-preview" className="space-y-2">
                      <p>
                        <span className="font-medium text-gray-800">Titel:</span> {preview.title}
                      </p>
                      <pre className="whitespace-pre-wrap break-words font-sans bg-gray-50 border border-gray-200 rounded-md p-2 max-h-48 overflow-auto">
                        {preview.description}
                      </pre>
                      {fieldEntries.length > 0 && (
                        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5">
                          {fieldEntries.map(([k, v]) => (
                            <div key={k} className="contents">
                              <dt className="text-gray-600">{k}</dt>
                              <dd className="break-all">{v}</dd>
                            </div>
                          ))}
                        </dl>
                      )}
                      {preview.license_note && <p>{preview.license_note}</p>}
                      {preview.credential_note && <p>Meldeschlüssel: {preview.credential_note}</p>}
                      {preview.contact_email_dropped && (
                        <p className="text-amber-800">
                          Hinweis: Die E-Mail für Rückfragen wird über den bisherigen Meldeweg nicht übertragen.
                        </p>
                      )}
                    </div>
                  )}
                  {preview && !previewIsCurrent && step !== 'done' && text.trim() && (
                    <button
                      type="button"
                      onClick={() => void loadPreview()}
                      disabled={previewLoading}
                      className={`min-h-6 text-primary font-medium underline rounded-sm ${focusRing}`}
                    >
                      Vorschau für den geänderten Text erstellen
                    </button>
                  )}
                </div>
              )}
            </div>

            <p>
              Sie haben einen Wunsch? Auf der Homepage sind Sie richtig:{' '}
              <a
                href={HOMEPAGE_CONTACT_URL}
                target="_blank"
                rel="noopener noreferrer"
                className={`text-primary font-medium underline underline-offset-2 hover:text-primary-dark rounded-sm ${focusRing}`}
              >
                {HOMEPAGE_LABEL}
              </a>
            </p>
            <p className="text-sm text-gray-600">
              Später erreichen Sie mich jederzeit über „Hilfe“ und dort „Fehler melden / Feedback“.
            </p>

            <div className="border-t border-gray-200 pt-4 space-y-3">
              <p className="flex items-start gap-2 text-sm">
                <Heart size={16} className="text-red-600 shrink-0 mt-0.5" aria-hidden="true" />
                <span>
                  PraxisZeit gefällt Ihnen?{' '}
                  <a
                    href={DONATION_URL}
                    target="_blank"
                    rel="noopener noreferrer"
                    className={`text-primary font-medium underline underline-offset-2 hover:text-primary-dark rounded-sm ${focusRing}`}
                  >
                    Unterstützen Sie eine kostenfreie Entwicklung.
                  </a>
                </span>
              </p>
              <p className="text-text-primary">Herzliche Grüße vom Entwickler von PraxisZeit</p>
            </div>
          </div>

          </div>

          {confirmDiscard && (
            <div role="alert" className="mx-5 sm:mx-7 mb-1 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-gray-900 shrink-0">
              <p className="font-semibold">Ihr Feedback ist noch nicht gesendet.</p>
              <p className="mt-0.5">Beim Schließen geht der Text verloren.</p>
              <div className="mt-2 flex flex-wrap gap-2">
                <button type="button" onClick={() => setConfirmDiscard(false)} className={secondaryButton} autoFocus>
                  Weiter schreiben
                </button>
                <button
                  type="button"
                  onClick={() => void close()}
                  className={`inline-flex items-center justify-center min-h-10 px-4 py-2 rounded-lg border border-red-300 bg-white text-red-700 hover:bg-red-50 text-sm font-medium ${focusRing}`}
                >
                  Verwerfen und schließen
                </button>
              </div>
            </div>
          )}

          <div className="px-5 sm:px-7 py-3 border-t border-gray-200 flex justify-end shrink-0 bg-white">
            <button type="button" onClick={requestClose} disabled={busy} className={secondaryButton}>
              Schließen
            </button>
          </div>
        </div>
      </DialogFocusTrap>
    </div>
  );
}
