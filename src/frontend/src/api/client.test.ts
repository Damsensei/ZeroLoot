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
});
