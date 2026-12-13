import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import {
  STATUS_AUTHENTICATED,
  STATUS_LOGIN,
  STATUS_SETUP,
  makeTestPassword,
  mockFetch,
  renderApp,
  sentBody,
} from '../test/utils';

const STATUS = 'GET /api/v1/auth/status';

describe('AuthGate', () => {
  it('shows the first-run setup screen when setup is required', async () => {
    mockFetch({ [STATUS]: { status: 200, body: STATUS_SETUP } });
    renderApp();
    expect(await screen.findByRole('heading', { name: 'Bienvenue dans ZeroLoot' })).toBeInTheDocument();
    expect(screen.getByLabelText('Confirmation du mot de passe')).toBeInTheDocument();
  });

  it('shows the login screen when not authenticated', async () => {
    mockFetch({ [STATUS]: { status: 200, body: STATUS_LOGIN } });
    renderApp();
    expect(await screen.findByRole('button', { name: 'Se connecter' })).toBeInTheDocument();
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument();
  });

  it('shows the app shell when authenticated', async () => {
    mockFetch({ [STATUS]: { status: 200, body: STATUS_AUTHENTICATED } });
    renderApp();
    const nav = await screen.findByRole('navigation', { name: 'Navigation principale' });
    for (const label of ['Tableau de bord', 'Offres', 'Paramètres', 'Système']) {
      expect(screen.getByRole('link', { name: label })).toBeInTheDocument();
    }
    expect(nav).toBeInTheDocument();
    expect(screen.getByText('admin')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Tableau de bord' })).toBeInTheDocument();
  });

  it('shows an error with retry when the server is unreachable', async () => {
    mockFetch({ [STATUS]: new TypeError('Failed to fetch') });
    renderApp();
    expect(await screen.findByRole('alert')).toHaveTextContent('Serveur injoignable');
    expect(screen.getByRole('button', { name: 'Réessayer' })).toBeInTheDocument();
  });

  it('returns to the login screen when an API call answers 401', async () => {
    mockFetch({
      [STATUS]: { status: 200, body: STATUS_AUTHENTICATED },
      'GET /api/v1/system/info': { status: 401, body: { detail: 'Not authenticated' } },
    });
    renderApp('/system');
    expect(await screen.findByRole('button', { name: 'Se connecter' })).toBeInTheDocument();
    expect(screen.getByText(/session a expiré/)).toBeInTheDocument();
  });

  it('logs out and shows the login screen', async () => {
    const fetchMock = mockFetch({
      [STATUS]: { status: 200, body: STATUS_AUTHENTICATED },
      'POST /api/v1/auth/logout': { status: 204 },
    });
    renderApp();
    await userEvent.click(await screen.findByRole('button', { name: 'Se déconnecter' }));
    expect(await screen.findByRole('button', { name: 'Se connecter' })).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/auth/logout',
      expect.objectContaining({
        method: 'POST',
        headers: expect.objectContaining({ 'Content-Type': 'application/json' }),
        body: '{}',
      }),
    );
  });

  it('stays logged in and shows an error when logout fails', async () => {
    mockFetch({
      [STATUS]: { status: 200, body: STATUS_AUTHENTICATED },
      'POST /api/v1/auth/logout': { status: 415, body: { detail: 'JSON requis' } },
    });
    renderApp();
    await userEvent.click(await screen.findByRole('button', { name: 'Se déconnecter' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Déconnexion impossible');
    expect(screen.getByRole('alert')).toHaveTextContent('JSON requis');
    expect(screen.getByRole('navigation', { name: 'Navigation principale' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Se déconnecter' })).toBeEnabled();
    expect(screen.queryByRole('button', { name: 'Se connecter' })).not.toBeInTheDocument();
  });

  it('stays logged in when the server is unreachable on logout', async () => {
    mockFetch({
      [STATUS]: { status: 200, body: STATUS_AUTHENTICATED },
      'POST /api/v1/auth/logout': new TypeError('Failed to fetch'),
    });
    renderApp();
    await userEvent.click(await screen.findByRole('button', { name: 'Se déconnecter' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Serveur injoignable');
    expect(screen.getByRole('navigation', { name: 'Navigation principale' })).toBeInTheDocument();
  });

  it('goes to the login screen when logout answers 401 (already logged out)', async () => {
    mockFetch({
      [STATUS]: { status: 200, body: STATUS_AUTHENTICATED },
      'POST /api/v1/auth/logout': { status: 401, body: { detail: 'Session requise' } },
    });
    renderApp();
    await userEvent.click(await screen.findByRole('button', { name: 'Se déconnecter' }));
    expect(await screen.findByRole('button', { name: 'Se connecter' })).toBeInTheDocument();
    expect(screen.queryByText(/session a expiré/)).not.toBeInTheDocument();
  });
});

describe('LoginForm', () => {
  const password = makeTestPassword();

  it('submits credentials and enters the app on success', async () => {
    const fetchMock = mockFetch({
      [STATUS]: { status: 200, body: STATUS_LOGIN },
      'POST /api/v1/auth/login': { status: 200, body: { username: 'admin' } },
    });
    renderApp();
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText('Nom d’utilisateur'), 'admin');
    await user.type(screen.getByLabelText('Mot de passe'), password);
    await user.click(screen.getByRole('button', { name: 'Se connecter' }));

    expect(await screen.findByRole('navigation', { name: 'Navigation principale' })).toBeInTheDocument();
    const call = fetchMock.mock.calls.find(([url]) => url === '/api/v1/auth/login');
    expect(call?.[1]).toMatchObject({
      method: 'POST',
      credentials: 'same-origin',
      headers: expect.objectContaining({ 'Content-Type': 'application/json' }),
    });
    expect(sentBody(call?.[1])).toEqual({ username: 'admin', password });
  });

  it('shows an error on 401 and stays on the login screen', async () => {
    mockFetch({
      [STATUS]: { status: 200, body: STATUS_LOGIN },
      'POST /api/v1/auth/login': { status: 401, body: { detail: 'Invalid credentials' } },
    });
    renderApp();
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText('Nom d’utilisateur'), 'admin');
    await user.type(screen.getByLabelText('Mot de passe'), makeTestPassword());
    await user.click(screen.getByRole('button', { name: 'Se connecter' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Identifiant ou mot de passe incorrect.');
    expect(screen.getByRole('button', { name: 'Se connecter' })).toBeEnabled();
    expect(screen.queryByText(/session a expiré/)).not.toBeInTheDocument();
  });
});

describe('SetupForm', () => {
  const password = makeTestPassword();

  async function fillSetup(first: string, confirmation: string) {
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText('Mot de passe'), first);
    await user.type(screen.getByLabelText('Confirmation du mot de passe'), confirmation);
    await user.click(screen.getByRole('button', { name: 'Créer le compte administrateur' }));
  }

  it('rejects a password shorter than 12 characters without calling the API', async () => {
    const fetchMock = mockFetch({ [STATUS]: { status: 200, body: STATUS_SETUP } });
    renderApp();
    const tooShort = 'x'.repeat(11);
    await fillSetup(tooShort, tooShort);
    expect(await screen.findByRole('alert')).toHaveTextContent('au moins 12 caractères');
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('rejects mismatching passwords without calling the API', async () => {
    const fetchMock = mockFetch({ [STATUS]: { status: 200, body: STATUS_SETUP } });
    renderApp();
    await fillSetup(makeTestPassword(), makeTestPassword());
    expect(await screen.findByRole('alert')).toHaveTextContent('ne correspondent pas');
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('creates the admin account and enters the app', async () => {
    const fetchMock = mockFetch({
      [STATUS]: { status: 200, body: STATUS_SETUP },
      'POST /api/v1/auth/setup': { status: 200, body: { username: 'admin' } },
    });
    renderApp();
    await fillSetup(password, password);
    expect(await screen.findByRole('navigation', { name: 'Navigation principale' })).toBeInTheDocument();
    const call = fetchMock.mock.calls.find(([url]) => url === '/api/v1/auth/setup');
    expect(sentBody(call?.[1])).toEqual({ username: 'admin', password });
  });

  it('shows the server message on 422', async () => {
    mockFetch({
      [STATUS]: { status: 200, body: STATUS_SETUP },
      'POST /api/v1/auth/setup': { status: 422, body: { detail: 'Mot de passe trop court.' } },
    });
    renderApp();
    await fillSetup(password, password);
    expect(await screen.findByRole('alert')).toHaveTextContent('Mot de passe trop court.');
  });

  it('goes to the login screen on 409 (already set up)', async () => {
    let statusCalls = 0;
    mockFetch({
      [STATUS]: () => ({ status: 200, body: statusCalls++ === 0 ? STATUS_SETUP : STATUS_LOGIN }),
      'POST /api/v1/auth/setup': { status: 409, body: { detail: 'Already set up' } },
    });
    renderApp();
    await fillSetup(password, password);
    await waitFor(() => expect(screen.getByRole('button', { name: 'Se connecter' })).toBeInTheDocument());
  });
});
