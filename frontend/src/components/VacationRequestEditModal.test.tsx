import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import type { FocusTrapProps } from 'focus-trap-react';
import VacationRequestEditModal from './VacationRequestEditModal';
import { confirmRequest, vacationPreview } from '../test/requestPreview';

const patchMock = vi.fn();
const previewMock = vi.fn();
vi.mock('../api/client', () => ({
  default: { patch: (...a: unknown[]) => patchMock(...a), post: (...a: unknown[]) => previewMock(...a) },
}));
const toast = { error: vi.fn(), success: vi.fn(), info: vi.fn(), warning: vi.fn() };
vi.mock('../contexts/ToastContext', () => ({ useToast: () => toast }));

// Optionen der Fokusfalle mitlesen; die Falle selbst läuft in jsdom nicht (test/setup.ts).
let trapOptions: FocusTrapProps['focusTrapOptions'];
vi.mock('./DialogFocusTrap', async (importOriginal) => {
  const { default: Real } = await importOriginal<typeof import('./DialogFocusTrap')>();
  return { default: (props: FocusTrapProps) => { trapOptions = props.focusTrapOptions; return <Real {...props} />; } };
});

const half = { id: 'r1', date: '2099-03-02', hours: 8, absence_type: 'vacation', half_day: true };

beforeEach(() => {
  patchMock.mockReset(); patchMock.mockResolvedValue({});
  previewMock.mockReset(); previewMock.mockResolvedValue({ data: vacationPreview() });
  Object.values(toast).forEach((f) => f.mockReset());
});

// abw-06 (Review 2026-11-11): Halbtag im Bearbeiten-Dialog, Stundenfeld nur bei Überstundenausgleich.
describe('<VacationRequestEditModal /> Halbtag und Stunden (abw-06)', () => {
  it('zeigt „Halber Tag“ vorbelegt und sendet das Abwählen', async () => {
    render(<VacationRequestEditModal request={half} mode="self" onClose={() => {}} onSaved={() => {}} />);
    const box = screen.getByLabelText(/Halber Tag/) as HTMLInputElement;
    expect(box.checked).toBe(true);
    fireEvent.click(box);
    fireEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    await confirmRequest();
    await waitFor(() => expect(patchMock).toHaveBeenCalled());
    expect(patchMock.mock.calls[0][1]).toEqual({ half_day: false });
  });

  it('Umbau auf einen Zeitraum schickt half_day=false mit (kein 400 vom Server)', async () => {
    render(<VacationRequestEditModal request={half} mode="self" onClose={() => {}} onSaved={() => {}} />);
    fireEvent.click(screen.getByLabelText('Zeitraum (mehrere Tage)'));
    const [, bis] = Array.from(document.querySelectorAll('input[type="date"]'));
    fireEvent.change(bis, { target: { value: '2099-03-04' } });
    expect(screen.queryByLabelText(/Halber Tag/)).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    await confirmRequest();
    await waitFor(() => expect(patchMock).toHaveBeenCalled());
    expect(patchMock.mock.calls[0][1]).toMatchObject({ end_date: '2099-03-04', half_day: false });
  });

  it('Stundenfeld nur beim Überstundenausgleich, sonst Hinweis auf das Tagessoll', () => {
    render(<VacationRequestEditModal request={half} mode="self" onClose={() => {}} onSaved={() => {}} />);
    expect(screen.queryByText(/^Stunden/)).toBeNull();
    expect(screen.getByText(/Tagessoll des jeweiligen Tages/)).toBeInTheDocument();
    fireEvent.change(screen.getByDisplayValue('Urlaub'), { target: { value: 'overtime' } });
    expect(screen.getByText(/^Stunden/)).toBeInTheDocument();
    expect(screen.queryByLabelText(/Halber Tag/)).toBeNull();
  });
});

// Audit R1-C-04: Felder über ihr Label erreichbar (Bildschirmleser).
describe('<VacationRequestEditModal /> Beschriftungen', () => {
  it('alle Felder haben ein verknüpftes Label', () => {
    render(<VacationRequestEditModal request={half} mode="self" onClose={() => {}} onSaved={() => {}} />);
    expect(screen.getByLabelText('Datum')).toHaveAttribute('type', 'date');
    expect(screen.getByLabelText('Typ').tagName).toBe('SELECT');
    expect(screen.getByLabelText('Notiz')).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Typ'), { target: { value: 'overtime' } });
    expect(screen.getByLabelText(/^Stunden/)).toHaveAttribute('type', 'number');
    fireEvent.click(screen.getByLabelText('Zeitraum (mehrere Tage)'));
    expect(screen.getByLabelText('Von')).toHaveAttribute('type', 'date');
    expect(screen.getByLabelText('Bis')).toHaveAttribute('type', 'date');
  });
});

// #628: eigene Anträge über den Prüfschritt, die Verwaltung speichert direkt.
describe('<VacationRequestEditModal /> Prüfschritt (#628)', () => {
  it('prüft den ganzen Antrag samt request_id, „Zurück“ behält die Eingabe', async () => {
    render(<VacationRequestEditModal request={half} mode="self" onClose={() => {}} onSaved={() => {}} />);
    fireEvent.change(screen.getByLabelText('Notiz'), { target: { value: 'Brückentag' } });
    fireEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    expect(await screen.findByText('Danach ist 2026 noch 1 Tag verplanbar.')).toBeInTheDocument();
    expect(previewMock).toHaveBeenCalledWith('/vacation-requests/preview', {
      request_id: 'r1', date: '2099-03-02', end_date: null, hours: 8, absence_type: 'vacation',
      note: 'Brückentag', half_day: true,
    });
    fireEvent.click(screen.getByRole('button', { name: 'Zurück' }));
    expect(screen.getByLabelText('Notiz')).toHaveValue('Brückentag');
    expect(patchMock).not.toHaveBeenCalled();
  });

  it('Escape im Prüfschritt führt zurück ins Formular statt zu schließen', async () => {
    const onClose = vi.fn();
    render(<VacationRequestEditModal request={half} mode="self" onClose={onClose} onSaved={() => {}} />);
    fireEvent.click(screen.getByLabelText(/Halber Tag/));
    fireEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    await screen.findByRole('button', { name: 'Antrag absenden' });
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.getByRole('button', { name: 'Weiter' })).toHaveFocus();
    expect(onClose).not.toHaveBeenCalled();
  });

  it('beim Senden ist kein Knopf bedienbar: Der Fokus bleibt auf dem Dialog', async () => {
    patchMock.mockReturnValue(new Promise(() => {}));
    render(<VacationRequestEditModal request={half} mode="self" onClose={() => {}} onSaved={() => {}} />);
    fireEvent.click(screen.getByLabelText(/Halber Tag/));
    fireEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    await confirmRequest();
    screen.getAllByRole('button').forEach((b) => expect(b).toBeDisabled());
    // Ohne Ausweichziel wirft focus-trap bei Tab („at least one tabbable node“).
    expect(document.querySelector(String(trapOptions?.fallbackFocus))).toBe(screen.getByRole('dialog'));
  });

  it('die Verwaltung speichert ohne Vorschau', async () => {
    render(<VacationRequestEditModal request={half} mode="admin" onClose={() => {}} onSaved={() => {}} />);
    fireEvent.click(screen.getByLabelText(/Halber Tag/));
    fireEvent.click(screen.getByRole('button', { name: 'Speichern' }));
    await waitFor(() => expect(patchMock).toHaveBeenCalledWith('/admin/vacation-requests/r1', { half_day: false }));
    expect(previewMock).not.toHaveBeenCalled();
  });
});
