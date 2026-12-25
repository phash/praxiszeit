import { act, render } from '@testing-library/react';
import { MemoryRouter, Routes, Route } from 'react-router-dom';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import axios, { AxiosError, type InternalAxiosRequestConfig } from 'axios';
import Layout from './Layout';
import apiClient, { setAccessToken } from '../api/client';
import { useAuthStore } from '../stores/authStore';
import { useSystemStore } from '../stores/systemStore';
import { resetBackupStatusCache } from '../utils/backupStatus';

// Audit 2026-12 (R2-E1-01): die Leerlaufgrenze des Refresh-Cookies (12 h) muss
// auch bei sichtbar offener Seite greifen. Echter api/client mit Interceptor,
// nur der Transport ist ersetzt: das Access-Token ist abgelaufen (jede Abfrage
// ohne frisches Token → 401). Polling und Rückkehr in den Tab dürfen dann nie
// /auth/refresh aufrufen; erst eine echte Nutzeraktion erneuert.

const originalAdapter = apiClient.defaults.adapter;
let validToken: string | null = null;

function reply(config: InternalAxiosRequestConfig, status: number, data: unknown = {}) {
  const response = { data, status, statusText: '', headers: {}, config, request: {} };
  if (status >= 200 && status < 300) return Promise.resolve(response as never);
  return Promise.reject(new AxiosError('request failed', String(status), config, {}, response as never));
}

function serve(config: InternalAxiosRequestConfig) {
  const auth = String(config.headers?.Authorization ?? '');
  if (!validToken || auth !== `Bearer ${validToken}`) return reply(config, 401, { detail: 'expired' });
  const url = config.url ?? '';
  if (url.includes('pending-count')) return reply(config, 200, { count: 0 });
  if (url.includes('clock-status')) return reply(config, 200, { is_clocked_in: false });
  return reply(config, 200, {});
}

function setHidden(hidden: boolean) {
  Object.defineProperty(document, 'hidden', { configurable: true, get: () => hidden });
  Object.defineProperty(document, 'visibilityState', {
    configurable: true,
    get: () => (hidden ? 'hidden' : 'visible'),
  });
}

beforeEach(() => {
  vi.useFakeTimers();
  resetBackupStatusCache();
  setHidden(false);
  // Anfangs gültig (Seite eben geladen), danach läuft das Token ab.
  validToken = 'tok-1';
  setAccessToken('tok-1');
  apiClient.defaults.adapter = serve as never;
  useAuthStore.setState({
    user: { role: 'admin', first_name: 'A', last_name: 'B', username: 'ab', track_hours: true } as never,
  });
  useSystemStore.setState({ info: { deployment_mode: 'onprem' } as never });
});

afterEach(() => {
  apiClient.defaults.adapter = originalAdapter;
  vi.restoreAllMocks();
  vi.useRealTimers();
  setAccessToken(null);
  delete (document as unknown as Record<string, unknown>).hidden;
  delete (document as unknown as Record<string, unknown>).visibilityState;
});

function mount() {
  return render(
    <MemoryRouter initialEntries={['/admin']}>
      <Routes>
        <Route element={<Layout />}>
          <Route path="admin" element={<div />} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
}

describe('Leerlauf bei offener Seite (R2-E1-01)', () => {
  it('13 Stunden Polling ohne Eingabe rufen nie /auth/refresh, die nächste Aktion schon', async () => {
    const refresh = vi
      .spyOn(axios, 'post')
      .mockImplementation(async () => {
        validToken = 'tok-2';
        return { data: { access_token: 'tok-2' } } as never;
      });
    mount();
    await act(async () => { await vi.advanceTimersByTimeAsync(10); });

    validToken = null; // Access-Token abgelaufen
    for (let i = 0; i < 13; i++) {
      await act(async () => { await vi.advanceTimersByTimeAsync(60 * 60_000); });
      // Rückkehr in den Tab zwischendurch
      setHidden(true);
      act(() => { document.dispatchEvent(new Event('visibilitychange')); });
      setHidden(false);
      act(() => { document.dispatchEvent(new Event('visibilitychange')); });
      act(() => { window.dispatchEvent(new Event('focus')); });
      await act(async () => { await vi.advanceTimersByTimeAsync(10); });
    }
    expect(refresh).not.toHaveBeenCalled();

    // Nutzeraktion (beliebige normale Abfrage) erneuert genau einmal.
    validToken = 'pending';
    await act(async () => { await apiClient.get('/dashboard/'); });
    expect(refresh).toHaveBeenCalledTimes(1);
  });

  it('nach der Erneuerung läuft das pausierte Polling weiter', async () => {
    vi.spyOn(axios, 'post').mockImplementation(async () => {
      validToken = 'tok-2';
      return { data: { access_token: 'tok-2' } } as never;
    });
    const seen: string[] = [];
    apiClient.defaults.adapter = ((config: InternalAxiosRequestConfig) => {
      seen.push(`${config.url}|${String(config.headers?.Authorization ?? '')}`);
      return serve(config);
    }) as never;
    mount();
    await act(async () => { await vi.advanceTimersByTimeAsync(10); });
    validToken = null;
    await act(async () => { await vi.advanceTimersByTimeAsync(3 * 60_000); });
    validToken = 'x';
    await act(async () => { await apiClient.get('/dashboard/'); });
    seen.length = 0;
    await act(async () => { await vi.advanceTimersByTimeAsync(60_000); });
    expect(seen.some((s) => s.includes('pending-count') && s.endsWith('Bearer tok-2'))).toBe(true);
  });

  it('Tab im Hintergrund: 13 Stunden lang keine Abfrage, kein Refresh', async () => {
    const refresh = vi.spyOn(axios, 'post');
    const seen: string[] = [];
    apiClient.defaults.adapter = ((config: InternalAxiosRequestConfig) => {
      seen.push(String(config.url));
      return serve(config);
    }) as never;
    mount();
    await act(async () => { await vi.advanceTimersByTimeAsync(10); });
    seen.length = 0;
    validToken = null;
    setHidden(true);
    act(() => { document.dispatchEvent(new Event('visibilitychange')); });
    await act(async () => { await vi.advanceTimersByTimeAsync(13 * 60 * 60_000); });
    expect(seen).toEqual([]);
    expect(refresh).not.toHaveBeenCalled();
  });

  it('mehrere Tabs: ein leerlaufender Tab meldet niemanden ab', async () => {
    // Ein Abmelden aus dem leerlaufenden Tab höbe token_version und beendete
    // auch die aktive Sitzung im Nachbartab — Hintergrund-401 darf daher weder
    // auth:session-expired auslösen noch /auth/logout rufen.
    const post = vi.spyOn(axios, 'post');
    const expired = vi.fn();
    window.addEventListener('auth:session-expired', expired);
    const seen: string[] = [];
    apiClient.defaults.adapter = ((config: InternalAxiosRequestConfig) => {
      seen.push(String(config.url));
      return serve(config);
    }) as never;
    mount();
    await act(async () => { await vi.advanceTimersByTimeAsync(10); });
    validToken = null;
    await act(async () => { await vi.advanceTimersByTimeAsync(13 * 60 * 60_000); });
    window.removeEventListener('auth:session-expired', expired);
    expect(expired).not.toHaveBeenCalled();
    expect(post).not.toHaveBeenCalled();
    expect(seen.some((u) => u.includes('logout'))).toBe(false);
  });
});
