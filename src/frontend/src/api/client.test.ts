import { describe, expect, it, vi } from 'vitest';
import { makeTestPassword, mockFetch } from '../test/utils';
import { ApiError, api, request, setUnauthorizedHandler } from './client';

describe('api client', () => {
  it('raises a typed ApiError with the FastAPI detail message', async () => {
    mockFetch({ 'GET /api/v1/x': { status: 409, body: { detail: 'Déjà configuré' } } });
    const error = await request('/api/v1/x').catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 409, message: 'Déjà configuré' });
  });

  it('joins FastAPI validation errors', async () => {
    mockFetch({ 'GET /api/v1/x': { status: 422, body: { detail: [{ msg: 'too short' }, { msg: 'bad' }] } } });
    await expect(request('/api/v1/x')).rejects.toMatchObject({ status: 422, message: 'too short bad' });
  });

  it('maps network failures to status 0', async () => {
    mockFetch({ 'GET /api/v1/x': new TypeError('Failed to fetch') });
    await expect(request('/api/v1/x')).rejects.toMatchObject({ status: 0 });
  });

  it('calls the unauthorized handler on 401, except for login', async () => {
    const handler = vi.fn();
    const unsubscribe = setUnauthorizedHandler(handler);
    mockFetch({
      'GET /api/v1/system/info': { status: 401 },
      'POST /api/v1/auth/login': { status: 401 },
    });
    await expect(api.login({ username: 'a', password: makeTestPassword() })).rejects.toMatchObject({ status: 401 });
    expect(handler).not.toHaveBeenCalled();
    await expect(api.systemInfo()).rejects.toMatchObject({ status: 401 });
    expect(handler).toHaveBeenCalledTimes(1);
    unsubscribe();
  });

  it('returns undefined on 204', async () => {
    mockFetch({ 'POST /api/v1/auth/logout': { status: 204 } });
    await expect(api.logout()).resolves.toBeUndefined();
  });

  it('sends logout as POST with a JSON content type and an empty JSON object body', async () => {
    const fetchMock = mockFetch({ 'POST /api/v1/auth/logout': { status: 204 } });
    await api.logout();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/v1/auth/logout');
    expect(init).toMatchObject({
      method: 'POST',
      credentials: 'same-origin',
      headers: expect.objectContaining({ 'Content-Type': 'application/json' }),
      body: '{}',
    });
  });

  it.each(['POST', 'PUT', 'PATCH', 'DELETE'] as const)(
    'always sends a JSON content type and body for %s',
    async (method) => {
      const fetchMock = mockFetch({ [`${method} /api/v1/x`]: { status: 204 } });
      await request('/api/v1/x', { method });
      const init = fetchMock.mock.calls[0][1];
      expect(init?.headers).toMatchObject({ 'Content-Type': 'application/json' });
      expect(init?.body).toBe('{}');
    },
  );

  it('sets the JSON content type on every mutating API call', async () => {
    const fetchMock = mockFetch({
      'POST /api/v1/auth/setup': { status: 200, body: { username: 'admin' } },
      'POST /api/v1/auth/login': { status: 200, body: { username: 'admin' } },
      'POST /api/v1/auth/logout': { status: 204 },
    });
    const credentials = { username: 'admin', password: makeTestPassword() };
    await api.setup(credentials);
    await api.login(credentials);
    await api.logout();
    expect(fetchMock).toHaveBeenCalledTimes(3);
    for (const [, init] of fetchMock.mock.calls) {
      expect(init?.headers).toMatchObject({ 'Content-Type': 'application/json' });
      expect(typeof init?.body).toBe('string');
    }
  });

  it('sends no body nor content type on GET', async () => {
    const fetchMock = mockFetch({ 'GET /api/v1/x': { status: 200, body: {} } });
    await request('/api/v1/x');
    const init = fetchMock.mock.calls[0][1];
    expect(init?.body).toBeUndefined();
    expect(init?.headers).not.toHaveProperty('Content-Type');
  });
});
