import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, it, expect, vi } from 'vitest';
import type { ReactNode } from 'react';
import { DocDrawer } from './DocDrawer';

vi.mock('./DialogFocusTrap', () => ({
  default: ({ children, active }: { children: ReactNode; active?: boolean }) => (
    <div data-testid="focus-trap" data-active={String(active ?? true)}>{children}</div>
  ),
}));

function drawer(open: boolean) {
  return render(
    <MemoryRouter>
      <DocDrawer open={open} onClose={() => {}} isAdmin={false} />
    </MemoryRouter>,
  );
}

// Audit R4-C-02 (WCAG 2.4.3): die Schublade setzte den Fokus, solange sie wegen des
// visibility-Übergangs noch unsichtbar war — focus() scheiterte still, Tab lief durch die
// Seite dahinter.
describe('DocDrawer Fokus', () => {
  it('geöffnet: sofort sichtbar (kein visibility-Übergang beim Öffnen) und in eingeschalteter Fokusfalle', () => {
    drawer(true);
    const d = screen.getByRole('dialog', { name: 'Dokumentation' });
    expect(d.className).not.toMatch(/\binvisible\b/);
    expect(d.className).not.toContain('visibility');
    expect(d.closest('[data-testid="focus-trap"]')).toHaveAttribute('data-active', 'true');
  });

  it('geschlossen: unsichtbar, Falle aus', () => {
    const { container } = drawer(false);
    const d = container.querySelector('[aria-label="Dokumentation"]')!;
    expect(d.className).toMatch(/\binvisible\b/);
    expect(d.closest('[data-testid="focus-trap"]')).toHaveAttribute('data-active', 'false');
  });
});
