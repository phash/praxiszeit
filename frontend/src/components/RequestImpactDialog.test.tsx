import { describe, it, expect, vi } from 'vitest';
import { act, render, screen, fireEvent, waitFor } from '@testing-library/react';
import RequestImpactDialog from './RequestImpactDialog';
import { useRequestImpact, type ImpactJob } from '../hooks/useRequestImpact';
import { vacationPreview } from '../test/requestPreview';
import type { RequestImpact } from '../api/requestPreview';

const IMPACT: RequestImpact = { kind: 'vacation', preview: vacationPreview() };

function Host({ job }: { job: ImpactJob }) {
  const impact = useRequestImpact();
  return (
    <>
      <button type="button" onClick={() => void impact.start(job)}>Weiter</button>
      <RequestImpactDialog impact={impact} recap="Urlaub, 28.12.2026 bis 29.12.2026" />
    </>
  );
}

function open(over: Partial<ImpactJob> = {}) {
  const job = {
    loadPreview: vi.fn(async () => IMPACT),
    send: vi.fn(async () => {}),
    onRejected: vi.fn(),
    ...over,
  };
  render(<Host job={job} />);
  fireEvent.click(screen.getByRole('button', { name: 'Weiter' }));
  return job;
}

function deferred<T>() {
  let resolve!: (v: T) => void;
  let reject!: (e: unknown) => void;
  const promise = new Promise<T>((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}

const sendButton = () => screen.getByRole('button', { name: 'Antrag absenden' });
const HEADLINE = 'Danach ist 2026 noch 1 Tag verplanbar.';

describe('<RequestImpactDialog /> (#628)', () => {
  it('zeigt die Auswirkung und schickt erst mit „Antrag absenden“', async () => {
    const job = open();
    expect(sendButton()).toBeDisabled(); // Vorschau läuft noch
    expect(await screen.findByText(HEADLINE)).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent(HEADLINE);
    expect(screen.getByText('Stand jetzt, die Verwaltung prüft erneut.')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Das ändert Ihr Antrag' })).toHaveFocus();
    expect(job.send).not.toHaveBeenCalled();
    fireEvent.click(sendButton());
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(job.send).toHaveBeenCalledTimes(1);
  });

  it('ein Doppelklick sendet nur einmal', async () => {
    const pending = deferred<void>();
    const job = open({ send: vi.fn(() => pending.promise) });
    await screen.findByText(HEADLINE);
    const button = sendButton();
    act(() => { button.click(); button.click(); }); // beide vor dem nächsten Rendern
    expect(job.send).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('button', { name: 'Wird gesendet …' })).toBeDisabled();
    fireEvent.keyDown(document, { key: 'Escape' }); // während des Sendens kein Zurück
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    await act(async () => pending.resolve());
  });

  it('der zweite Klick eines Doppelklicks auf „Weiter“ sendet nicht', async () => {
    const job = open();
    await screen.findByText(HEADLINE);
    fireEvent.click(sendButton(), { detail: 2 });
    expect(job.send).not.toHaveBeenCalled();
  });

  it('verwirft die späte Antwort einer verlassenen Vorschau', async () => {
    const first = deferred<RequestImpact>();
    const late: RequestImpact = { kind: 'vacation', preview: vacationPreview({ years: [], days: 9 }) };
    const loadPreview = vi.fn<() => Promise<RequestImpact>>()
      .mockReturnValueOnce(first.promise).mockResolvedValue(IMPACT);
    open({ loadPreview });
    fireEvent.click(screen.getByRole('button', { name: 'Zurück' }));
    expect(screen.queryByRole('dialog')).toBeNull();
    await act(async () => first.resolve(late));
    expect(screen.queryByRole('dialog')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    expect(await screen.findByText(HEADLINE)).toBeInTheDocument();
    expect(screen.queryByText(/9 Tage/)).toBeNull();
  });

  it('Ablehnung des Servers: zurück ins Formular mit der Meldung', async () => {
    const err = { response: { status: 400, data: { detail: 'Nicht genügend Urlaubstage' } } };
    const job = open({ loadPreview: vi.fn(async () => { throw err; }) });
    await waitFor(() => expect(job.onRejected).toHaveBeenCalledWith(err));
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('Vorschau fällt aus: „Erneut prüfen“ oder „Trotzdem absenden“', async () => {
    const loadPreview = vi.fn<() => Promise<RequestImpact>>()
      .mockRejectedValueOnce({ response: { status: 503 } }).mockRejectedValueOnce(new Error('offline'))
      .mockResolvedValue(IMPACT);
    const job = open({ loadPreview });
    fireEvent.click(await screen.findByRole('button', { name: 'Erneut prüfen' }));
    await waitFor(() => expect(loadPreview).toHaveBeenCalledTimes(2));
    fireEvent.click(await screen.findByRole('button', { name: 'Trotzdem absenden' }));
    await waitFor(() => expect(job.send).toHaveBeenCalledTimes(1));
  });

  it('Senden scheitert technisch: Meldung im Prüfschritt, erneutes Absenden möglich', async () => {
    const send = vi.fn<() => Promise<void>>()
      .mockRejectedValueOnce(new Error('offline')).mockResolvedValue();
    open({ send });
    await screen.findByText(HEADLINE);
    fireEvent.click(sendButton());
    expect(await screen.findByRole('alert')).toHaveTextContent('Der Antrag konnte nicht gesendet werden.');
    fireEvent.click(sendButton());
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(send).toHaveBeenCalledTimes(2);
  });

  it('Escape führt zurück ins Formular', async () => {
    const job = open();
    await screen.findByText(HEADLINE);
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(job.send).not.toHaveBeenCalled();
  });
});
