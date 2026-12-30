import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { useMaxHoursReason } from './useMaxHoursReason';
import { useSystemStore } from '../stores/systemStore';
import { httpError, MAX_HOURS_FIELD, MAX_HOURS_MISSING, REASON } from '../test/maxHours';

const S4 = 'Bei mehr als 9 Stunden Arbeitszeit ist eine Pause von mindestens 45 Minuten erforderlich (ArbZG §4).';
const S4_REASON = 'Keine Ablösung vorhanden';

function Harness({ submit, onResult }: {
  submit: (extra: object) => Promise<string>; onResult: (r: unknown) => void;
}) {
  const { submitWithReasons, maxHoursDialog } = useMaxHoursReason();
  return (
    <>
      <button onClick={() => { submitWithReasons(submit).then(onResult, onResult); }}>Los</button>
      {maxHoursDialog}
    </>
  );
}

let promptSpy: ReturnType<typeof vi.spyOn>;
beforeEach(() => {
  useSystemStore.setState({ info: { deployment_mode: 'onprem', version: '' }, isLoaded: true });
  promptSpy = vi.spyOn(window, 'prompt').mockReturnValue(S4_REASON);
});
afterEach(() => promptSpy.mockRestore());

async function answer(text: string) {
  fireEvent.change(await screen.findByLabelText(MAX_HOURS_FIELD), { target: { value: text } });
  fireEvent.click(screen.getByRole('button', { name: 'Mit Begründung speichern' }));
}

describe('useMaxHoursReason', () => {
  // Verwaltungswege: erst 400 (§4), dann 422 (10 h). Eigene Route: umgekehrt.
  it.each([
    ['erst Pause, dann 10 Stunden', [httpError(400, S4), httpError(422, MAX_HOURS_MISSING)]],
    ['erst 10 Stunden, dann Pause', [httpError(422, MAX_HOURS_MISSING), httpError(400, S4)]],
  ])('schickt am Ende beide Begründungen mit: %s', async (_name, errors) => {
    const submit = vi.fn<(extra: object) => Promise<string>>()
      .mockRejectedValueOnce(errors[0]).mockRejectedValueOnce(errors[1]).mockResolvedValue('ok');
    const onResult = vi.fn();
    render(<Harness submit={submit} onResult={onResult} />);
    fireEvent.click(screen.getByText('Los'));
    await answer(REASON);
    await waitFor(() => expect(onResult).toHaveBeenCalledWith('ok'));
    expect(submit).toHaveBeenCalledTimes(3);
    expect(submit).toHaveBeenLastCalledWith({ break_waiver_reason: S4_REASON, max_hours_exception_reason: REASON });
    expect(promptSpy).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('zu kurz: Fehler am Feld, nichts gesendet; Abbrechen gibt den Serverfehler zurück', async () => {
    const err = httpError(422, MAX_HOURS_MISSING);
    const submit = vi.fn<(extra: object) => Promise<string>>().mockRejectedValue(err);
    const onResult = vi.fn();
    render(<Harness submit={submit} onResult={onResult} />);
    fireEvent.click(screen.getByText('Los'));
    expect(await screen.findByRole('dialog', { name: 'Mehr als 10 Stunden am Tag' })).toHaveAccessibleDescription(MAX_HOURS_MISSING);
    await answer('kurz');
    const field = screen.getByLabelText(MAX_HOURS_FIELD);
    expect(field).toHaveAttribute('aria-invalid', 'true');
    expect(field).toHaveAccessibleDescription(/zu kurz/);
    await waitFor(() => expect(field).toHaveFocus());
    expect(submit).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: 'Abbrechen' }));
    await waitFor(() => expect(onResult).toHaveBeenCalledWith(err));
    expect(submit).toHaveBeenCalledTimes(1);
  });
});
