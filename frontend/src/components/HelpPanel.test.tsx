import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import HelpPanel from './HelpPanel';

vi.mock('./FeedbackDialog', () => ({ default: () => null }));

function open(path: string, onClose = vi.fn()) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <HelpPanel isOpen onClose={onClose} />
    </MemoryRouter>,
  );
  return onClose;
}

describe('HelpPanel', () => {
  it('shows the handbook link for /time-tracking', () => {
    open('/time-tracking');
    const link = screen.getByRole('link', { name: /Im Handbuch ansehen/ });
    expect(link.getAttribute('href')).toBe('/help/mitarbeitende#zeiterfassung-stempeln-eintraege');
  });

  it('closes the panel when the link is clicked', () => {
    const onClose = open('/admin/users');
    const link = screen.getByRole('link', { name: /Im Handbuch ansehen/ });
    expect(link.getAttribute('href')).toMatch(/^\/help\/praxisleitung#/);
    fireEvent.click(link);
    expect(onClose).toHaveBeenCalled();
  });

  it('resolves a route with a parameter (Monatsjournal einer Person)', () => {
    open('/admin/users/3f2a9c1e-0000-4000-8000-000000000001/journal');
    expect(screen.getByRole('dialog', { name: 'Hilfe: Monatsjournal' })).toBeInTheDocument();
  });

  it('does not match a longer or shorter path to the parameter route', () => {
    open('/admin/users/3f2a9c1e/journal/extra');
    expect(screen.getByRole('dialog', { name: 'Hilfe: Hilfe & Navigation' })).toBeInTheDocument();
  });

  it.each([
    ['/shift-planning', 'Schichtplan'],
    ['/admin/vacation-approvals', 'Abwesenheitsanträge'],
    ['/admin/import', 'XLS-Import'],
    ['/admin/backups', 'Datensicherung'],
    ['/admin/users', 'Benutzerverwaltung'],
  ])('shows its own help on %s', (path, title) => {
    open(path);
    expect(screen.getByRole('dialog', { name: `Hilfe: ${title}` })).toBeInTheDocument();
  });

  it('shows no handbook link on the fallback page', () => {
    open('/unbekannt');
    expect(screen.queryByRole('link', { name: /Im Handbuch ansehen/ })).toBeNull();
  });
});
