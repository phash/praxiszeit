import { useCallback, useState } from 'react';
import MaxHoursReasonDialog from '../components/MaxHoursReasonDialog';
import { submitWithBreakWaiver } from '../utils/breakWaiverRetry';
import { submitWithMaxHoursReason, type MaxHoursExtra } from '../utils/maxHoursReason';

interface Pending {
  message: string;
  returnFocus: HTMLElement | null;
  resolve: (reason: string | null) => void;
}

/**
 * Wege der Verwaltung (Journal, Detailfenster, Genehmigung): verlangt der Server
 * eine Begründung für mehr als 10 Stunden, fragt ein Dialog danach und der Aufruf
 * wird wiederholt. Abbrechen gibt den Serverfehler an den Aufrufer zurück.
 * `maxHoursDialog` muss im Baum der Seite stehen.
 */
export function useMaxHoursReason(confirmLabel = 'Mit Begründung speichern') {
  const [pending, setPending] = useState<Pending | null>(null);

  const submitWithReason = useCallback(<T,>(
    submit: (extra: MaxHoursExtra) => Promise<T>, memo?: { reason?: string },
  ): Promise<T> => {
    const returnFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const ask = (message: string) => new Promise<string | null>((resolve) => {
      setPending({ message, returnFocus, resolve });
    });
    return submitWithMaxHoursReason(submit, ask, memo);
  }, []);

  /** Zeiteintrag speichern: dazu die Rückfrage zur Pausenausnahme (§ 4). Der Server
   *  meldet beides nacheinander — am Ende gehen beide Begründungen mit. */
  const submitWithReasons = useCallback(<T,>(
    submit: (extra: MaxHoursExtra & { break_waiver_reason?: string }) => Promise<T>,
  ): Promise<T> => {
    const memo: { reason?: string } = {};
    return submitWithBreakWaiver((waiver) => submitWithReason((extra) => submit({ ...waiver, ...extra }), memo));
  }, [submitWithReason]);

  const close = (reason: string | null) => {
    pending?.resolve(reason);
    setPending(null);
  };
  const maxHoursDialog = pending && (
    <MaxHoursReasonDialog
      message={pending.message}
      confirmLabel={confirmLabel}
      returnFocus={pending.returnFocus}
      onSubmit={close}
      onCancel={() => close(null)}
    />
  );
  return { submitWithReason, submitWithReasons, maxHoursDialog };
}
