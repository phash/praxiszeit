import { describe, it, expect, beforeEach, vi } from 'vitest';
import { createElement } from 'react';
import { render, screen } from '@testing-library/react';
import apiClient from '../api/client';

vi.mock('../api/client', () => ({ default: { get: vi.fn() } }));
import { useSystemStore, DEFAULT_SHIFT_WEEKDAYS } from './systemStore';

function setInfo(partial: Record<string, unknown>) {
  useSystemStore.setState({
    info: { deployment_mode: 'onprem', version: '', ...partial } as any,
    isLoaded: true,
  });
}

describe('systemStore.getShiftPlanningWeekdays (#371)', () => {
  beforeEach(() => {
    useSystemStore.setState({ info: null, isLoaded: false });
  });

  it('defaults to Mo–Fr when info is not loaded', () => {
    expect(useSystemStore.getState().getShiftPlanningWeekdays()).toEqual(DEFAULT_SHIFT_WEEKDAYS);
    expect(DEFAULT_SHIFT_WEEKDAYS).toEqual([0, 1, 2, 3, 4]);
  });

  it('defaults to Mo–Fr when the field is missing or empty', () => {
    setInfo({});
    expect(useSystemStore.getState().getShiftPlanningWeekdays()).toEqual([0, 1, 2, 3, 4]);
    setInfo({ shift_planning_weekdays: [] });
    expect(useSystemStore.getState().getShiftPlanningWeekdays()).toEqual([0, 1, 2, 3, 4]);
  });

  it('returns the configured weekdays, sorted', () => {
    setInfo({ shift_planning_weekdays: [4, 0, 2] });
    expect(useSystemStore.getState().getShiftPlanningWeekdays()).toEqual([0, 2, 4]);
  });

  it('supports a weekend-only configuration', () => {
    setInfo({ shift_planning_weekdays: [5, 6] });
    expect(useSystemStore.getState().getShiftPlanningWeekdays()).toEqual([5, 6]);
  });
});

describe('systemStore-Selektoren liefern stabile Referenzen (zustand 5)', () => {
  // zustand 5 vergleicht Selektor-Ergebnisse wie React (Object.is). Ein
  // Selektor, der bei unverändertem Zustand jedes Mal ein neues Array liefert,
  // löst eine Endlos-Render-Schleife aus ("getSnapshot should be cached").
  it('getShiftPlanningWeekdays gibt bei gleichem info dieselbe Referenz zurück', () => {
    setInfo({ shift_planning_weekdays: [4, 0, 2] });
    const a = useSystemStore.getState().getShiftPlanningWeekdays();
    const b = useSystemStore.getState().getShiftPlanningWeekdays();
    expect(a).toEqual([0, 2, 4]);
    expect(b).toBe(a);
  });

  it('liefert nach neuer Konfiguration den neuen Wert', () => {
    setInfo({ shift_planning_weekdays: [4, 0, 2] });
    const a = useSystemStore.getState().getShiftPlanningWeekdays();
    setInfo({ shift_planning_weekdays: [5, 6] });
    expect(useSystemStore.getState().getShiftPlanningWeekdays()).toEqual([5, 6]);
    expect(useSystemStore.getState().getShiftPlanningWeekdays()).not.toBe(a);
  });

  it('eine Komponente mit dem Selektor rendert ohne Endlosschleife', () => {
    setInfo({ shift_planning_weekdays: [1, 0] });
    function Probe() {
      const wd = useSystemStore((s) => s.getShiftPlanningWeekdays());
      return createElement('span', null, wd.join(','));
    }
    const errors = vi.spyOn(console, 'error').mockImplementation(() => {});
    try {
      render(createElement(Probe));
      expect(screen.getByText('0,1')).toBeInTheDocument();
      expect(errors).not.toHaveBeenCalled();
    } finally {
      errors.mockRestore();
    }
  });
});

describe('systemStore.getMinimumWage (#377)', () => {
  beforeEach(() => {
    useSystemStore.setState({ info: null, isLoaded: false });
  });

  it('returns null until system info is loaded', () => {
    expect(useSystemStore.getState().getMinimumWage()).toBeNull();
  });

  it('returns the minimum_wage payload once info is present', () => {
    setInfo({ minimum_wage: { current: 13.9, since: '2026-01-01', next: { value: 14.6, from: '2027-01-01' } } });
    const mw = useSystemStore.getState().getMinimumWage();
    expect(mw?.current).toBe(13.9);
    expect(mw?.since).toBe('2026-01-01');
    expect(mw?.next?.value).toBe(14.6);
  });
});

describe('systemStore.isBreakExceptionAllowed (#499)', () => {
  beforeEach(() => {
    useSystemStore.setState({ info: null, isLoaded: false });
  });

  it('defaults to true while /system/info is not loaded (bisheriges Verhalten)', () => {
    expect(useSystemStore.getState().isBreakExceptionAllowed()).toBe(true);
  });

  it('defaults to true when the field is missing', () => {
    setInfo({});
    expect(useSystemStore.getState().isBreakExceptionAllowed()).toBe(true);
  });

  it('is false only for an explicit false', () => {
    setInfo({ break_exception_allowed: false });
    expect(useSystemStore.getState().isBreakExceptionAllowed()).toBe(false);
    setInfo({ break_exception_allowed: true });
    expect(useSystemStore.getState().isBreakExceptionAllowed()).toBe(true);
  });
});

describe('systemStore.fetch (auth-09)', () => {
  beforeEach(() => {
    useSystemStore.setState({ info: null, isLoaded: false });
    (apiClient.get as any).mockReset();
  });

  it('keeps the loaded state when a reload fails', async () => {
    setInfo({ shift_planning_enabled: true, onboarding_enabled: true });
    (apiClient.get as any).mockRejectedValueOnce(new Error('offline'));
    await useSystemStore.getState().fetch();
    expect(useSystemStore.getState().isShiftPlanningEnabled()).toBe(true);
    expect(useSystemStore.getState().isLoaded).toBe(true);
  });

  it('falls back to defaults only when nothing was loaded yet', async () => {
    (apiClient.get as any).mockRejectedValueOnce(new Error('offline'));
    await useSystemStore.getState().fetch();
    expect(useSystemStore.getState().info?.shift_planning_enabled).toBe(false);
    expect(useSystemStore.getState().isLoaded).toBe(true);
  });
});
