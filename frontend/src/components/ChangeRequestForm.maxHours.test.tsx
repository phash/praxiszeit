import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import ChangeRequestForm from './ChangeRequestForm';
import { useSystemStore } from '../stores/systemStore';
import { changePreview, confirmRequest } from '../test/requestPreview';
import { httpError, MAX_HOURS_FIELD, MAX_HOURS_MISSING, REASON } from '../test/maxHours';

const postMock = vi.fn();
vi.mock('../api/client', () => ({
  default: { get: vi.fn().mockResolvedValue({ data: [] }), post: (...a: unknown[]) => postMock(...a), put: vi.fn(), delete: vi.fn() },
}));

const PREVIEW = '/change-requests/preview';
const next = () => fireEvent.submit(document.querySelector('form') as HTMLFormElement);
const calls = (url: string) => postMock.mock.calls.filter((c) => c[0] === url).map((c) => c[1]);

beforeEach(() => {
  postMock.mockReset();
  useSystemStore.setState({ info: { deployment_mode: 'onprem', version: '' }, isLoaded: true });
});

describe('<ChangeRequestForm /> mehr als 10 Stunden', () => {
  it('fragt nach der Begründung, sobald die Vorschau sie verlangt, und schickt sie mit', async () => {
    postMock.mockImplementation((url: string, body: Record<string, unknown>) => {
      if (url === PREVIEW) {
        return body.proposed_max_hours_exception_reason
          ? Promise.resolve({ data: changePreview() }) : Promise.reject(httpError(422, MAX_HOURS_MISSING));
      }
      return Promise.resolve({ data: { warnings: [] } });
    });
    const onSuccess = vi.fn();
    render(<ChangeRequestForm entry={null} requestType="create" onClose={vi.fn()} onSuccess={onSuccess} />);
    expect(screen.queryByLabelText(MAX_HOURS_FIELD)).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Bis'), { target: { value: '19:15' } });
    fireEvent.change(screen.getByLabelText('Pause (Min.)'), { target: { value: '45' } });
    fireEvent.change(screen.getByLabelText(/^Begründung \*/), { target: { value: 'vergessen' } });
    next();

    const field = await screen.findByLabelText(MAX_HOURS_FIELD);
    expect(field).toHaveAccessibleDescription(/würde 10:30 h betragen/);
    await waitFor(() => expect(field).toHaveFocus());

    fireEvent.change(field, { target: { value: 'kurz' } });
    next();
    expect(field).toHaveAccessibleDescription(/mindestens 10 Zeichen/);
    expect(calls(PREVIEW)).toHaveLength(1);

    fireEvent.change(field, { target: { value: ` ${REASON} ` } });
    next();
    await confirmRequest();
    await waitFor(() => expect(onSuccess).toHaveBeenCalled());
    expect(calls('/change-requests')[0]).toMatchObject({ proposed_max_hours_exception_reason: REASON });
  });

  it('verlangt sie nach einer Änderung der Zeiten nicht mehr', async () => {
    postMock.mockRejectedValueOnce(httpError(422, MAX_HOURS_MISSING)).mockResolvedValue({ data: changePreview() });
    render(<ChangeRequestForm entry={null} requestType="create" onClose={vi.fn()} onSuccess={vi.fn()} />);
    fireEvent.change(screen.getByLabelText(/^Begründung \*/), { target: { value: 'vergessen' } });
    next();
    fireEvent.change(await screen.findByLabelText(MAX_HOURS_FIELD), { target: { value: REASON } });
    fireEvent.change(screen.getByLabelText('Bis'), { target: { value: '16:00' } });
    expect(screen.queryByLabelText(MAX_HOURS_FIELD)).not.toBeInTheDocument();
    next();
    await screen.findByRole('button', { name: 'Antrag absenden' });
    expect(calls(PREVIEW)[1]).not.toHaveProperty('proposed_max_hours_exception_reason');
  });

  it('Anrechnung über 10 Stunden: freiwilliges Feld, leer geht der Antrag trotzdem ab', async () => {
    postMock.mockResolvedValue({ data: changePreview() });
    const entry = {
      id: 'te1', date: '2026-06-01', start_time: '08:00:00', end_time: '17:15:00', break_minutes: 45,
      raw_start_time: '08:00:00', raw_end_time: '19:15:00',
    };
    render(<ChangeRequestForm entry={entry} requestType="update" requestCredit onClose={vi.fn()} onSuccess={vi.fn()} />);
    expect(screen.getByLabelText(MAX_HOURS_FIELD)).toHaveAccessibleName(/freiwillig/);
    fireEvent.change(screen.getByLabelText(/^Begründung \*/), { target: { value: 'gearbeitet' } });
    next();
    await screen.findByRole('button', { name: 'Antrag absenden' });
    expect(calls(PREVIEW)[0]).not.toHaveProperty('proposed_max_hours_exception_reason');
  });
});
