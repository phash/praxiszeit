import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import VacationStartDialog from './VacationStartDialog';

const getMock = vi.fn();
const putMock = vi.fn();
vi.mock('../api/client', () => ({
  default: { get: (...a: unknown[]) => getMock(...a), put: (...a: unknown[]) => putMock(...a) },
}));
const toast = { error: vi.fn(), success: vi.fn(), info: vi.fn(), warning: vi.fn() };
vi.mock('../contexts/ToastContext', () => ({ useToast: () => toast }));

const row = (id: string, first: string, last: string, extra: object = {}) => ({
  user_id: id, first_name: first, last_name: last, created_on: '2026-05-12',
  entitlement_days: 30, carryover_days: 0, booked_days: 10,
  taken_before_days: null, remaining_days: 20, needs_check: true, ...extra,
});
const ROWS = [
  row('u1', 'Petra', 'Schulz'),
  row('u2', 'Jonas', 'Weber', { booked_days: 20, remaining_days: 10 }),
  row('u3', 'Lena', 'Braun'),
  row('u4', 'Olga', 'Fischer', { needs_check: false, taken_before_days: 2, remaining_days: 18 }),
];
const body = (rows: object[] = ROWS, extra: object = {}) => ({
  data: { year: 2026, closed: false, open_count: 3, rows, ...extra },
});
const field = (name: string) =>
  screen.getByLabelText(`Vor dem Start genommen (Tage): ${name}`) as HTMLInputElement;
const type = (name: string, value: string) => fireEvent.change(field(name), { target: { value } });

async function open(rows?: object[], extra?: object) {
  getMock.mockResolvedValue(body(rows, extra));
  const onClose = vi.fn();
  const onSaved = vi.fn();
  render(<VacationStartDialog year={2026} onClose={onClose} onSaved={onSaved} />);
  await screen.findByRole('button', { name: 'Speichern' });
  await waitFor(() => expect(screen.queryByText('Lädt …')).toBeNull());
  return { onClose, onSaved };
}

beforeEach(() => {
  getMock.mockReset();
  putMock.mockReset();
  Object.values(toast).forEach((f) => f.mockReset());
});
afterEach(() => {
  delete (window as { matchMedia?: unknown }).matchMedia;
});

describe('<VacationStartDialog />', () => {
  it('ist ein benannter Dialog mit einer Tabelle für alle offenen Personen', async () => {
    await open();
    expect(getMock).toHaveBeenCalledWith('/admin/vacation-start/2026');
    expect(screen.getByRole('dialog', { name: 'Urlaub vor dem Start 2026' })).toHaveAttribute('aria-modal', 'true');
    const line = within(field('Petra Schulz').closest('tr')!);
    expect(line.getByText('30 Tage')).toBeInTheDocument();
    expect(line.getByText('10 Tage')).toBeInTheDocument();
    expect(field('Petra Schulz').value).toBe(''); // leer = noch offen
    expect(document.activeElement).toBe(field('Petra Schulz')); // sofort lostippen
  });

  it('rechnet den Rest sofort mit und markiert ein Minus, ohne zu sperren', async () => {
    await open();
    type('Jonas Weber', '7,5');
    expect(screen.getByTestId('vacation-start-rest-u2')).toHaveTextContent('2,5 Tage');
    type('Jonas Weber', '12');
    const rest = screen.getByTestId('vacation-start-rest-u2');
    expect(rest).toHaveTextContent('−2 Tage');
    expect(rest).toHaveTextContent('mehr als vorhanden');
    expect(screen.getByRole('button', { name: 'Speichern' })).toBeEnabled();
  });

  it('„Übrige: nichts genommen (0)“ füllt nur die leeren Felder; ein Speichern für alle', async () => {
    const { onClose, onSaved } = await open();
    type('Petra Schulz', '12');
    fireEvent.click(screen.getByRole('button', { name: 'Übrige: nichts genommen (0)' }));
    expect(field('Petra Schulz').value).toBe('12');
    expect(field('Jonas Weber').value).toBe('0');
    putMock.mockResolvedValue({ data: { ...body().data, open_count: 0, warning: 'Hinweis vom Server' } });
    fireEvent.click(screen.getByRole('button', { name: 'Speichern' }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(putMock).toHaveBeenCalledTimes(1);
    expect(putMock).toHaveBeenCalledWith('/admin/vacation-start/2026', {
      items: [
        { user_id: 'u1', taken_before_days: 12 },
        { user_id: 'u2', taken_before_days: 0 },
        { user_id: 'u3', taken_before_days: 0 },
      ],
    });
    expect(onSaved).toHaveBeenCalledTimes(1);
    expect(toast.success).toHaveBeenCalledWith('Urlaub vor dem Start 2026 gespeichert');
    expect(toast.warning).toHaveBeenCalledWith('Hinweis vom Server');
  });

  it('„Übrige“ gibt den Fokus an „Speichern“ weiter, auch ohne vorherige Eingabe', async () => {
    await open();
    fireEvent.click(screen.getByRole('button', { name: 'Übrige: nichts genommen (0)' }));
    expect(screen.queryByRole('button', { name: 'Übrige: nichts genommen (0)' })).toBeNull();
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Speichern' }));
  });

  it('schickt nur geänderte Personen und nennt, wie viele noch offen sind', async () => {
    await open();
    expect(screen.getByRole('button', { name: 'Speichern' })).toBeDisabled();
    type('Lena Braun', '3');
    putMock.mockResolvedValue({ data: { ...body().data, open_count: 2 } });
    fireEvent.click(screen.getByRole('button', { name: 'Speichern' }));
    await waitFor(() => expect(putMock).toHaveBeenCalledWith('/admin/vacation-start/2026', {
      items: [{ user_id: 'u3', taken_before_days: 3 }],
    }));
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith(
      'Urlaub vor dem Start 2026 gespeichert. Noch offen: 2 Personen.',
    ));
  });

  it('zeigt Personen ohne offene Frage erst auf Wunsch; eine Angabe lässt sich leeren', async () => {
    await open();
    expect(screen.queryByLabelText(/Olga Fischer/)).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: '1 weitere Person anzeigen' }));
    expect(field('Olga Fischer').value).toBe('2');
    type('Olga Fischer', '');
    expect(screen.getByTestId('vacation-start-rest-u4')).toHaveTextContent('20 Tage');
    putMock.mockResolvedValue(body());
    fireEvent.click(screen.getByRole('button', { name: 'Speichern' }));
    await waitFor(() => expect(putMock).toHaveBeenCalledWith('/admin/vacation-start/2026', {
      items: [{ user_id: 'u4', taken_before_days: null }],
    }));
  });

  it('Enter springt durch die Felder, danach auf „Übrige“ und ohne leere Felder auf „Speichern“', async () => {
    await open();
    field('Petra Schulz').focus();
    fireEvent.keyDown(field('Petra Schulz'), { key: 'Enter' });
    expect(document.activeElement).toBe(field('Jonas Weber'));
    fireEvent.keyDown(field('Jonas Weber'), { key: 'Enter' });
    fireEvent.keyDown(field('Lena Braun'), { key: 'Enter' });
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Übrige: nichts genommen (0)' }));
    ['Petra Schulz', 'Jonas Weber', 'Lena Braun'].forEach((n) => type(n, '1'));
    field('Lena Braun').focus();
    fireEvent.keyDown(field('Lena Braun'), { key: 'Enter' });
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Speichern' }));
    expect(putMock).not.toHaveBeenCalled();
  });

  it('meldet eine unlesbare Eingabe am Feld und speichert nicht', async () => {
    await open();
    type('Petra Schulz', '200');
    expect(field('Petra Schulz')).toHaveAttribute('aria-invalid', 'true');
    expect(screen.getByText('0 bis 100, z. B. 7,5')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Speichern' }));
    expect(putMock).not.toHaveBeenCalled();
    expect(document.activeElement).toBe(field('Petra Schulz'));
  });

  it('bleibt bei einem Fehler offen und behält die Eingaben', async () => {
    const { onClose, onSaved } = await open();
    type('Petra Schulz', '12');
    putMock.mockRejectedValue({ response: { data: { detail: 'Person nicht gefunden' } } });
    fireEvent.click(screen.getByRole('button', { name: 'Speichern' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Person nicht gefunden');
    expect(field('Petra Schulz').value).toBe('12');
    expect(onClose).not.toHaveBeenCalled();
    expect(onSaved).not.toHaveBeenCalled();
  });

  it('fragt vor dem Schließen mit ungespeicherten Eingaben nach', async () => {
    const { onClose } = await open();
    type('Petra Schulz', '12');
    fireEvent.click(screen.getByRole('button', { name: 'Abbrechen' }));
    expect(onClose).not.toHaveBeenCalled();
    fireEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Verwerfen' }));
    expect(onClose).toHaveBeenCalled();
  });

  it('schließt ohne Eingaben sofort', async () => {
    const { onClose } = await open();
    fireEvent.click(screen.getByRole('button', { name: 'Abbrechen' }));
    expect(onClose).toHaveBeenCalled();
  });

  it('sagt bei einem abgeschlossenen Jahr, dass der Abschluss erneut laufen muss', async () => {
    await open(ROWS, { closed: true });
    expect(screen.getByText(/2026 ist bereits abgeschlossen/)).toHaveTextContent(
      'Jahresabschluss 2026 bitte erneut erstellen',
    );
  });

  it('bietet nach einem Ladefehler „Erneut laden“ an', async () => {
    getMock.mockRejectedValueOnce(new Error('weg'));
    render(<VacationStartDialog year={2026} onClose={vi.fn()} onSaved={vi.fn()} />);
    const retry = await screen.findByRole('button', { name: 'Erneut laden' });
    getMock.mockResolvedValue(body());
    fireEvent.click(retry);
    expect(await screen.findByLabelText('Vor dem Start genommen (Tage): Petra Schulz')).toBeInTheDocument();
  });

  it('zeigt am Handy Karten statt der Tabelle', async () => {
    (window as unknown as { matchMedia: unknown }).matchMedia = () => ({
      matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn(),
    });
    await open();
    expect(screen.queryByRole('table')).toBeNull();
    type('Petra Schulz', '12');
    expect(screen.getByTestId('vacation-start-rest-u1')).toHaveTextContent('8 Tage');
  });
});
