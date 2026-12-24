import { describe, it, expect } from 'vitest';
import { rotationAnchor, rotationFormError, scheduleAt, type ScheduleSnapshot } from './workingHoursSnapshot';
import { emptyWeek } from '../../../utils/workBlocks';
import type { WorkingHoursChange } from './workingHoursTypes';

const contract = { vacation_days: 30, track_hours: true, milog_working_time_account: false,
  agreed_monthly_hours: null, use_fixed_monthly_target: false };
const rotation = { anchor: '2026-07-13', weeks: [{ hours: [8, 8, 8, 8, 8], blocks: null }, { hours: [0, 0, 0, 0, 0], blocks: null }] };
const fallback: ScheduleSnapshot = {
  weekly_hours: 20, use_daily_schedule: true, day_hours: [4, 4, 4, 4, 4], work_days_per_week: 3, blocks: null, contract, rotation,
};
const row = { id: 'c1', user_id: 'u1', effective_from: '2026-07-13', weekly_hours: 20, created_at: '', use_daily_schedule: true, rotation } as WorkingHoursChange;

describe('workingHoursSnapshot im Wechsel (#613 Review)', () => {
  it('N1: vor der ersten Verlaufszeile gibt es keinen Wechsel', () => {
    expect(scheduleAt([row], '2026-06-01', fallback).rotation).toBeNull();
    expect(scheduleAt([row], '2026-07-20', fallback).rotation).toEqual(rotation);
  });

  it('H1/M4: ungültige oder unfertige Daten ergeben keinen Stichtag', () => {
    const form = { anchor: null, weeks: [] };
    expect(rotationAnchor(form, '')).toBeNull();
    expect(rotationAnchor({ ...form, anchor: '0002-12-16' }, '2026-07-26')).toBeNull();
    expect(rotationAnchor({ ...form, anchor: '2026-02-30' }, '2026-07-26')).toBeNull();
    expect(rotationAnchor(form, '2026-07-26')).toBe('2026-07-20');
    expect(rotationAnchor({ ...form, anchor: '2026-12-16' }, '')).toBe('2026-12-14');
  });

  it('freie Blockwoche ist im Wechsel erlaubt; Fehler nur, wenn ALLE Wochen 0 h haben', () => {
    const week = emptyWeek().map((d, i) => (i === 0 ? { blocks: [{ start: '08:00', end: '12:00' }], pause_minutes: 0 } : d));
    const hours = [0, 0, 0, 0, 0];
    expect(rotationFormError({ anchor: null, weeks: [{ hours, blocks: week }, { hours, blocks: emptyWeek() }] }, 'blocks')).toBeNull();
    expect(rotationFormError({ anchor: null, weeks: [{ hours, blocks: emptyWeek() }, { hours, blocks: emptyWeek() }] }, 'blocks'))
      .toBe('Im Wechsel braucht mindestens eine Woche Stunden.');
    const brokenPause = emptyWeek().map((d, i) => (i === 0 ? { blocks: [], pause_minutes: 30 } : d));
    expect(rotationFormError({ anchor: null, weeks: [{ hours, blocks: week }, { hours, blocks: brokenPause }] }, 'blocks'))
      .toMatch(/^Woche 2: /);
  });
});
