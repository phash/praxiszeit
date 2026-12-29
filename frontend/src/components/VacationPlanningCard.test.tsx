import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import VacationPlanningCard from './VacationPlanningCard';

const getMock = vi.fn();
vi.mock('../api/client', () => ({
  default: { get: (...a: unknown[]) => getMock(...a) },
}));

const nextYear = new Date().getFullYear() + 1;
const account = {
  year: nextYear,
  budget_days: 30,
  used_days: 3,
  remaining_days: 27,
  entitlement_days: 30,
  carryover_days: 0,
  closure_days: 2,
  pending_days: 3,
  plannable_days: 24,
};

beforeEach(() => {
  getMock.mockReset();
  getMock.mockResolvedValue({ data: account });
});

describe('VacationPlanningCard (#585)', () => {
  it('lädt das Konto des angezeigten Jahres und zeigt die Planungszahlen', async () => {
    render(<VacationPlanningCard year={nextYear} />);

    expect(await screen.findByTestId('vacation-plannable')).toHaveTextContent('24 Tage');
    expect(getMock).toHaveBeenCalledWith(`/dashboard/vacation?year=${nextYear}`);
    expect(screen.getByText('davon 2 Tage Betriebsferien')).toBeInTheDocument();
    expect(screen.getByText('Beantragt (offen)').nextElementSibling).toHaveTextContent('3 Tage');
    expect(screen.getByText('Rest nach Buchungen').nextElementSibling).toHaveTextContent('27 Tage');
  });

  it('weist für ein künftiges Jahr ohne Übertrag auf den Jahresabschluss hin', async () => {
    render(<VacationPlanningCard year={nextYear} />);

    expect(await screen.findByText(`Resturlaub aus ${nextYear - 1} kommt erst mit dem Jahresabschluss dazu.`))
      .toBeInTheDocument();
  });

  it('zeigt einen vorhandenen Übertrag und keinen Hinweis', async () => {
    getMock.mockResolvedValue({ data: { ...account, budget_days: 34.5, carryover_days: 4.5, plannable_days: 28.5 } });
    render(<VacationPlanningCard year={nextYear} />);

    expect(await screen.findByText('+ 4,5 Tage Übertrag')).toBeInTheDocument();
    expect(screen.queryByText(/kommt erst mit dem Jahresabschluss/)).not.toBeInTheDocument();
  });

  it('zeigt einen negativen Übertrag als Minusurlaub statt „+ -2"', async () => {
    getMock.mockResolvedValue({ data: { ...account, budget_days: 28, carryover_days: -2, plannable_days: 22 } });
    render(<VacationPlanningCard year={nextYear} />);

    expect(await screen.findByText(`− 2 Tage Übertrag (Minusurlaub aus ${nextYear - 1})`)).toBeInTheDocument();
    expect(screen.queryByText(/\+ -/)).not.toBeInTheDocument();
  });

  it('markiert eine Überplanung rot', async () => {
    getMock.mockResolvedValue({ data: { ...account, plannable_days: -1.5 } });
    render(<VacationPlanningCard year={nextYear} />);

    const value = await screen.findByTestId('vacation-plannable');
    expect(value).toHaveTextContent('-1,5 Tage');
    expect(value.className).toContain('text-red-600');
  });

  it('lädt bei neuer Abwesenheitsliste neu und blendet sich bei Fehler aus', async () => {
    const { rerender, container } = render(<VacationPlanningCard year={nextYear} absences={[]} />);
    await screen.findByTestId('vacation-plannable');

    getMock.mockRejectedValue(new Error('offline'));
    rerender(<VacationPlanningCard year={nextYear} absences={[]} />);

    await waitFor(() => expect(container).toBeEmptyDOMElement());
    expect(getMock).toHaveBeenCalledTimes(2);
  });
});

describe('VacationPlanningCard: Rest aus dem Vorjahr (#627)', () => {
  const show = (extra: object, year = nextYear) => {
    getMock.mockResolvedValue({ data: { ...account, year, ...extra } });
    render(<VacationPlanningCard year={year} />);
    return screen.findByTestId('vacation-plannable');
  };

  it('nennt den voraussichtlichen Übertrag statt des Hinweises auf den Jahresabschluss', async () => {
    await show({ provisional_carryover_days: 1, plannable_days: 25 });
    expect(screen.getByText(`+ voraussichtlich 1 Tag aus ${nextYear - 1}`)).toBeInTheDocument();
    expect(screen.queryByText(/mit dem Jahresabschluss/)).not.toBeInTheDocument();
  });

  it('nennt ein voraussichtliches Minus als Minusurlaub', async () => {
    await show({ provisional_carryover_days: -2, plannable_days: 22 });
    expect(screen.getByText(`− voraussichtlich 2 Tage (Minusurlaub aus ${nextYear - 1})`)).toBeInTheDocument();
  });

  it('behauptet ohne Rest nichts', async () => {
    await show({ provisional_carryover_days: 0, carryover_pending: false });
    expect(screen.queryByText(/voraussichtlich/)).not.toBeInTheDocument();
    expect(screen.queryByText(/mit dem Jahresabschluss/)).not.toBeInTheDocument();
  });

  it('sagt bei carryover_pending, dass der Rest mit dem Jahresabschluss kommt', async () => {
    await show({ provisional_carryover_days: 0, carryover_pending: true });
    expect(screen.getByText(`Der Rest aus ${nextYear - 1} kommt mit dem Jahresabschluss dazu.`)).toBeInTheDocument();
    expect(screen.queryByText(/kommt erst mit dem Jahresabschluss/)).not.toBeInTheDocument();
  });

  it('behält für das übernächste Jahr den Hinweis auf den Jahresabschluss', async () => {
    await show({ provisional_carryover_days: 0 }, nextYear + 1);
    expect(screen.getByText(`Resturlaub aus ${nextYear} kommt erst mit dem Jahresabschluss dazu.`)).toBeInTheDocument();
  });

  it.each([[3, 'Tage sind'], [1, 'Tag ist']])('nennt %s schon für das Folgejahr verplante Tage', async (n, word) => {
    await show({ reserved_for_next_year_days: n }, nextYear - 1);
    expect(screen.getByText(`${n} ${word} schon für ${nextYear} verplant.`)).toBeInTheDocument();
  });

  it('nennt im laufenden Jahr den offenen Urlaub aus dem Vorjahr ohne Verfall', async () => {
    await show({ previous_year_open_days: 3, previous_year_deadline: null }, nextYear - 1);
    expect(screen.getByText(
      `Noch 3 Urlaubstage aus ${nextYear - 2} offen. PraxisZeit streicht sie nicht automatisch.`,
    )).toBeInTheDocument();
  });

  it('zeigt die Startangabe', async () => {
    await show({ taken_before_days: 12 });
    expect(screen.getByText('davon vor dem Start genommen: 12 Tage')).toBeInTheDocument();
  });
});
