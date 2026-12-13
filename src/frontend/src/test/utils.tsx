import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { vi } from 'vitest';
import { App } from '../App';
import type { AuthStatus } from '../api/types';

export type MockReply = { status: number; body?: unknown } | Error;
type Handler = MockReply | ((init: RequestInit | undefined, url: string) => MockReply | Promise<MockReply>);

/**
 * Stubs global fetch. Keys are "METHOD /path" or "METHOD /path?query"; an exact match (query included) wins,
 * otherwise the key without query string is used. Handlers receive the init and the full requested URL.
 * Unknown routes answer 404.
 */
export function mockFetch(routes: Record<string, Handler>) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.pathname : input.url;
    const method = init?.method ?? 'GET';
    const handler = routes[`${method} ${url}`] ?? routes[`${method} ${url.split('?')[0]}`];
    const reply = typeof handler === 'function' ? await handler(init, url) : (handler ?? { status: 404 });
    if (reply instanceof Error) throw reply;
    const body = reply.status === 204 || reply.body === undefined ? null : JSON.stringify(reply.body);
    return new Response(body, { status: reply.status, headers: { 'Content-Type': 'application/json' } });
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

export const STATUS_SETUP: AuthStatus = { setup_required: true, authenticated: false, username: null };
export const STATUS_LOGIN: AuthStatus = { setup_required: false, authenticated: false, username: null };
export const STATUS_AUTHENTICATED: AuthStatus = { setup_required: false, authenticated: true, username: 'admin' };

/** Random alphanumeric test password generated at runtime (no credential literal in the code). */
export const makeTestPassword = (len = 16): string =>
  Array.from(crypto.getRandomValues(new Uint8Array(len)), (b) => (b % 36).toString(36)).join('');

export function renderApp(path = '/') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

/** Parses the JSON body sent with a mocked fetch call. */
export function sentBody(init: RequestInit | undefined): unknown {
  return typeof init?.body === 'string' ? JSON.parse(init.body) : undefined;
}
