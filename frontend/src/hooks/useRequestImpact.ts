import { useCallback, useEffect, useRef, useState } from 'react';
import type { RequestImpact } from '../api/requestPreview';
import { getErrorMessage } from '../utils/errorMessage';

/**
 * #628: ein Antrag im Prüfschritt. `send` schickt genau die Daten, die
 * `loadPreview` geprüft hat — beide werden bei „Weiter“ festgelegt.
 */
export interface ImpactJob {
  loadPreview: () => Promise<RequestImpact>;
  send: () => Promise<void>;
  /** Der Server nimmt den Antrag so nicht an: zurück ins Formular, das die Meldung zeigt. */
  onRejected: (err: unknown) => void;
}

type Phase = 'idle' | 'checking' | 'ready' | 'unavailable' | 'sending';

interface ImpactState {
  phase: Phase;
  impact: RequestImpact | null;
  error: string | null;
}

export interface RequestImpactController extends ImpactState {
  /** Der Prüfschritt ist offen (Formular ausblenden bzw. Dialog zeigen). */
  active: boolean;
  start: (job: ImpactJob) => Promise<void>;
  retry: () => void;
  back: () => void;
  submit: () => Promise<void>;
}

const IDLE: ImpactState = { phase: 'idle', impact: null, error: null };

/** Kein Urteil über den Antrag: keine Antwort, Serverfehler, Zeitüberschreitung, Ratengrenze. */
function isTechnicalFailure(err: unknown): boolean {
  const response = (err as { response?: { status?: number } } | null)?.response;
  if (!response) return true;
  const status = response.status ?? 400;
  return status >= 500 || status === 408 || status === 429;
}

export function useRequestImpact(): RequestImpactController {
  const [state, setState] = useState<ImpactState>(IDLE);
  const job = useRef<ImpactJob | null>(null);
  // Späte Antworten einer verlassenen oder überholten Vorschau verwerfen.
  const seq = useRef(0);
  // Doppelklick-Schutz: der Zustand greift erst nach dem nächsten Rendern, die Ref sofort.
  const inFlight = useRef<'checking' | 'sending' | null>(null);

  useEffect(() => () => { seq.current += 1; }, []);

  const start = useCallback(async (next: ImpactJob) => {
    if (inFlight.current) return;
    inFlight.current = 'checking';
    job.current = next;
    const mine = ++seq.current;
    setState({ phase: 'checking', impact: null, error: null });
    try {
      const impact = await next.loadPreview();
      if (mine !== seq.current) return;
      inFlight.current = null;
      setState({ phase: 'ready', impact, error: null });
    } catch (err) {
      if (mine !== seq.current) return;
      inFlight.current = null;
      if (isTechnicalFailure(err)) {
        setState({ phase: 'unavailable', impact: null, error: null });
      } else {
        setState(IDLE);
        next.onRejected(err);
      }
    }
  }, []);

  const retry = useCallback(() => {
    if (job.current) void start(job.current);
  }, [start]);

  const back = useCallback(() => {
    if (inFlight.current === 'sending') return;
    seq.current += 1;
    inFlight.current = null;
    setState(IDLE);
  }, []);

  const { phase, impact } = state;
  const submit = useCallback(async () => {
    if (inFlight.current || !job.current || (phase !== 'ready' && phase !== 'unavailable')) return;
    inFlight.current = 'sending';
    setState({ phase: 'sending', impact, error: null });
    try {
      await job.current.send();
      setState(IDLE);
    } catch (err) {
      if (isTechnicalFailure(err)) {
        setState({ phase, impact, error: getErrorMessage(err, 'Der Antrag konnte nicht gesendet werden.') });
      } else {
        setState(IDLE);
        job.current.onRejected(err);
      }
    } finally {
      inFlight.current = null;
    }
  }, [phase, impact]);

  return { ...state, active: phase !== 'idle', start, retry, back, submit };
}

/**
 * Zurück im Formular: Fokus auf die Meldung, sonst auf „Weiter“ — der
 * Prüfschritt mit dem zuletzt fokussierten Knopf ist dann weg.
 */
export function useFormFocus(active: boolean) {
  const errorRef = useRef<HTMLDivElement>(null);
  const nextRef = useRef<HTMLButtonElement>(null);
  const wasActive = useRef(false);
  useEffect(() => {
    if (wasActive.current && !active) (errorRef.current ?? nextRef.current)?.focus();
    wasActive.current = active;
  }, [active]);
  return { errorRef, nextRef };
}
