import { create } from 'zustand';
import apiClient from '../api/client';

export type DeploymentMode = 'saas' | 'onprem';

interface SystemInfo {
  deployment_mode: DeploymentMode;
  version: string;
  beta?: boolean;
  onboarding_enabled?: boolean;
  shift_planning_enabled?: boolean;
  // #371: configurable planner weekdays (0=Mo … 6=So), Default Mo–Fr.
  shift_planning_weekdays?: number[];
  // #377: gesetzlicher Mindestlohn (€/h) + Gültigkeit + nächste Stufe.
  minimum_wage?: MinimumWage;
  // #499: darf „Pflicht-Pause war nicht möglich" angeboten werden? (Default an)
  break_exception_allowed?: boolean;
}

export interface MinimumWage {
  current: number;
  since: string; // ISO date
  next: { value: number; from: string } | null;
}

// #371: default planner weekdays (Mo–Fr) when the config is missing/unloaded.
export const DEFAULT_SHIFT_WEEKDAYS = [0, 1, 2, 3, 4];

// Selektoren müssen bei unverändertem Zustand dieselbe Referenz liefern:
// zustand 5 vergleicht wie React per Object.is, ein jedes Mal neu sortiertes
// Array löst sonst eine Endlos-Render-Schleife aus
// (useSystemStore((s) => s.getShiftPlanningWeekdays()) in ShiftPlanning).
let weekdaysSource: number[] | undefined;
let weekdaysSorted: number[] = DEFAULT_SHIFT_WEEKDAYS;
function sortedWeekdays(wd: number[] | undefined): number[] {
  if (!wd || wd.length === 0) return DEFAULT_SHIFT_WEEKDAYS;
  if (wd !== weekdaysSource) {
    weekdaysSource = wd;
    weekdaysSorted = [...wd].sort((a, b) => a - b);
  }
  return weekdaysSorted;
}

interface SystemState {
  info: SystemInfo | null;
  isLoaded: boolean;
  fetch: () => Promise<void>;
  isSaas: () => boolean;
  isOnprem: () => boolean;
  isBeta: () => boolean;
  isOnboardingEnabled: () => boolean;
  isShiftPlanningEnabled: () => boolean;
  getShiftPlanningWeekdays: () => number[];
  getMinimumWage: () => MinimumWage | null;
  isBreakExceptionAllowed: () => boolean;
}

// Conservative default: treat as on-prem until the /api/system/info response
// lands. This prevents SaaS-only UI (public signup, billing links) from
// flickering in on single-tenant installs while hydrate is in flight.
export const useSystemStore = create<SystemState>((set, get) => ({
  info: null,
  isLoaded: false,

  fetch: async () => {
    try {
      const { data } = await apiClient.get<SystemInfo>('/system/info');
      set({ info: data, isLoaded: true });
    } catch {
      // auth-09: ein gescheiterter Neuladeversuch (z. B. nach dem Speichern einer
      // Einstellung) darf einen gültigen Stand nicht mit dem Fallback überschreiben.
      if (get().info !== null) {
        set({ isLoaded: true });
        return;
      }
      // onboarding_enabled: false im Fehler-Fallback — laesst sich die Einstellung
      // nicht laden, NICHT die Tour zeigen (sonst erschiene sie trotz Admin-
      // Deaktivierung, weil ein fehlendes Feld als "an" gilt).
      set({
        info: { deployment_mode: 'onprem', version: '', onboarding_enabled: false, shift_planning_enabled: false },
        isLoaded: true,
      });
    }
  },

  isSaas: () => get().info?.deployment_mode === 'saas',
  isOnprem: () => get().info?.deployment_mode !== 'saas',
  isBeta: () => get().info?.beta === true,
  // Default an: solange /system/info nicht geladen ist ODER das Feld fehlt, wird
  // das Onboarding gezeigt (nur ein explizites false unterdrückt es).
  isOnboardingEnabled: () => get().info?.onboarding_enabled !== false,
  // Default AUS (#305): Schichtplanung ist ein Feature-Flag, das nur ein Admin
  // aktivieren kann. Nur ein explizites true schaltet die UI frei (konservativ,
  // analog isBeta) — solange /system/info nicht geladen ist, bleibt sie aus.
  isShiftPlanningEnabled: () => get().info?.shift_planning_enabled === true,
  // #371: configured planner weekdays; falls back to Mo–Fr when unset/empty so
  // the week view always has at least the default columns.
  getShiftPlanningWeekdays: () => sortedWeekdays(get().info?.shift_planning_weekdays),
  // #377: current statutory minimum wage (null until /system/info lands).
  getMinimumWage: () => get().info?.minimum_wage ?? null,
  // #499: Default AN (bisheriges Verhalten) — nur ein explizites false blendet
  // die Ausnahme „Pflicht-Pause war nicht möglich" aus. Der Server setzt den
  // Schalter ohnehin an jedem Schreibpfad selbst durch (400), die Oberfläche
  // soll nur nicht nach etwas fragen, das abgelehnt würde.
  isBreakExceptionAllowed: () => get().info?.break_exception_allowed !== false,
}));
