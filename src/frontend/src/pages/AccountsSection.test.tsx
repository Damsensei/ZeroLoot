import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { Account } from '../api/types';
import { checkSteamId } from '../accounts/steam';
import { makeAccount, makeFakeSteamApiKey, makeFakeSteamId, makeNotificationSettings } from '../test/fixtures';
import { STATUS_AUTHENTICATED, mockFetch, renderApp, sentBody } from '../test/utils';

const A = '/api/v1/accounts';
type Routes = Parameters<typeof mockFetch>[0];

function routes(overrides: Routes = {}, accounts: Account[] = [makeAccount()]): Routes {
  return Object.assign(
    {
      'GET /api/v1/auth/status': { status: 200, body: STATUS_AUTHENTICATED },
      'GET /api/v1/system/info': { status: 200, body: { encryption_available: true } },
      [`GET ${A}`]: { status: 200, body: accounts },
      [`GET ${A}/settings`]: { status: 200, body: { notify_skip_owned: true } },
      'GET /api/v1/notifications/channels': { status: 200, body: [] },
      'GET /api/v1/notifications/settings': { status: 200, body: makeNotificationSettings() },
      'GET /api/v1/notifications/history': { status: 200, body: { items: [], total: 0, page: 1, page_size: 10 } },
      'GET /api/v1/platforms': { status: 200, body: { items: [] } },
    },
    overrides,
  );
}

async function openSettings(r: Routes) {
  const fetchMock = mockFetch(r);
  renderApp('/settings');
  await screen.findByRole('heading', { name: 'Comptes' });
  return fetchMock;
}

const accountItem = (name: string) =>
  within(screen.getByRole('list', { name: 'Comptes de plateforme' })).getByRole('listitem', { name });

const addForm = () => screen.getByRole('form', { name: 'Ajouter un compte Steam' });

function callsTo(fetchMock: ReturnType<typeof mockFetch>, method: string, path: string) {
  return fetchMock.mock.calls.filter(([url, init]) => url === path && (init?.method ?? 'GET') === method);
}

async function fillForm(label: string, steamId: string, key: string) {
  const user = userEvent.setup();
  const form = within(addForm());
  await user.type(form.getByLabelText('Libellé'), label);
  await user.type(form.getByLabelText('SteamID64 ou URL de profil'), steamId);
  await user.type(form.getByLabelText('Clé Web API Steam'), key);
  await user.click(form.getByRole('button', { name: 'Ajouter le compte' }));
}

describe('Steam identifier validation', () => {
  it('accepts a SteamID64 or a /profiles/ URL, rejects vanity and other URLs', () => {
    const id = makeFakeSteamId();
    expect(checkSteamId(id)).toEqual({ ok: true });
    expect(checkSteamId(`https://steamcommunity.com/profiles/${id}`)).toEqual({ ok: true });
    expect(checkSteamId(`https://steamcommunity.com/profiles/${id}/`)).toEqual({ ok: true });
    expect(checkSteamId(id.slice(1))).toMatchObject({ ok: false });
    expect(checkSteamId(`http://steamcommunity.com/profiles/${id}`)).toMatchObject({ ok: false });
    expect(checkSteamId(`https://evil.example.test/profiles/${id}`)).toMatchObject({ ok: false });
    expect(checkSteamId('https://steamcommunity.com/id/pseudo')).toMatchObject({
      ok: false,
      message: expect.stringContaining('URL personnalisées ne sont pas prises en charge') as string,
    });
  });
});

describe('AccountsSection', () => {
  it('lists accounts with state, masked key, last check and the DLC notice', async () => {
    await openSettings(
      routes({}, [
        makeAccount(),
        makeAccount({ id: 2, label: 'Secondaire', state: 'error', message: 'Clé API refusée', enabled: false }),
      ]),
    );
    const item = await waitFor(() => accountItem('Compte principal'));
    expect(within(item).getByText('76500000000000001')).toBeInTheDocument();
    expect(within(item).getByText('••••AB12')).toBeInTheDocument();
    expect(within(item).getByText('OK')).toBeInTheDocument();
    expect(within(item).getByText(/Dernier contrôle :/)).not.toHaveTextContent('jamais');
    expect(within(item).getByRole('checkbox', { name: 'Activer le compte Compte principal' })).toBeChecked();

    const second = accountItem('Secondaire');
    expect(within(second).getByText('Erreur')).toBeInTheDocument();
    expect(within(second).getByText('Clé API refusée')).toBeInTheDocument();
    expect(within(second).getByRole('button', { name: 'Vérifier le compte Secondaire' })).toBeDisabled();
    expect(screen.getByText(/possession des DLC n’est pas vérifiable/)).toBeInTheDocument();
    expect(screen.queryByText(/prochaine phase/)).toBeNull();
  });

  it('shows the API key help: official link, secrecy warning, password field', async () => {
    await openSettings(routes());
    const form = within(addForm());
    const link = form.getByRole('link', { name: /steamcommunity\.com\/dev\/apikey/ });
    expect(link).toHaveAttribute('href', 'https://steamcommunity.com/dev/apikey');
    expect(link).toHaveAttribute('target', '_blank');
    expect(link).toHaveAttribute('rel', 'noopener noreferrer');
    expect(form.getByText(/Gardez-la secrète : elle donne accès à votre compte Steam en lecture\./)).toBeInTheDocument();
    const keyInput = form.getByLabelText('Clé Web API Steam');
    expect(keyInput).toHaveAttribute('type', 'password');
    expect(keyInput).toHaveAttribute('autocomplete', 'off');
  });

  it('adds an account: correct POST body, key cleared and never rendered afterwards', async () => {
    const key = makeFakeSteamApiKey();
    const steamId = makeFakeSteamId();
    let created = false;
    const fetchMock = await openSettings(
      routes({
        [`POST ${A}`]: () => {
          created = true;
          return { status: 201, body: makeAccount({ id: 2, label: 'Nouveau', steam_id: steamId }) };
        },
        [`GET ${A}`]: () => ({
          status: 200,
          body: created ? [makeAccount(), makeAccount({ id: 2, label: 'Nouveau', steam_id: steamId })] : [makeAccount()],
        }),
      }),
    );
    await fillForm('Nouveau', `https://steamcommunity.com/profiles/${steamId}`, key);

    expect(await screen.findByRole('status')).toHaveTextContent('Compte « Nouveau » ajouté.');
    const [post] = callsTo(fetchMock, 'POST', A);
    expect(post?.[1]?.headers).toMatchObject({ 'Content-Type': 'application/json' });
    expect(sentBody(post?.[1])).toEqual({
      platform: 'steam',
      label: 'Nouveau',
      steam_id: `https://steamcommunity.com/profiles/${steamId}`,
      api_key: key,
      enabled: true,
    });
    await waitFor(() => accountItem('Nouveau'));
    const form = within(addForm());
    expect(form.getByLabelText('Clé Web API Steam')).toHaveValue('');
    expect(form.getByLabelText('Libellé')).toHaveValue('');
    expect(screen.queryByDisplayValue(key)).toBeNull();
    expect(document.body.innerHTML).not.toContain(key);
  });

  it('refuses a vanity URL or an invalid SteamID client-side without calling the API', async () => {
    const fetchMock = await openSettings(routes());
    await fillForm('Test', 'https://steamcommunity.com/id/pseudo', makeFakeSteamApiKey());
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Les URL personnalisées ne sont pas prises en charge, utilisez l’URL /profiles/ ou le SteamID64',
    );

    const steamInput = within(addForm()).getByLabelText('SteamID64 ou URL de profil');
    await userEvent.clear(steamInput);
    await userEvent.type(steamInput, '12345');
    await userEvent.click(screen.getByRole('button', { name: 'Ajouter le compte' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Identifiant Steam invalide');
    expect(callsTo(fetchMock, 'POST', A)).toHaveLength(0);
  });

  it('shows the 422 and 503 details from the server and clears the key', async () => {
    let reply = { status: 422, body: { detail: 'SteamID64 invalide' } };
    await openSettings(routes({ [`POST ${A}`]: () => reply }));
    const key = makeFakeSteamApiKey();
    await fillForm('Test', makeFakeSteamId(), key);
    expect(await screen.findByRole('alert')).toHaveTextContent('Impossible d’ajouter le compte : SteamID64 invalide');
    expect(within(addForm()).getByLabelText('Clé Web API Steam')).toHaveValue('');
    expect(document.body.innerHTML).not.toContain(key);

    reply = { status: 503, body: { detail: 'Chiffrement indisponible : clé maîtresse absente' } };
    await userEvent.type(within(addForm()).getByLabelText('Clé Web API Steam'), makeFakeSteamApiKey());
    await userEvent.click(screen.getByRole('button', { name: 'Ajouter le compte' }));
    expect(await screen.findByText(/Chiffrement indisponible : clé maîtresse absente/)).toBeInTheDocument();
  });

  it('disables the form and the check button when encryption is unavailable', async () => {
    await openSettings(routes({ 'GET /api/v1/system/info': { status: 200, body: { encryption_available: false } } }));
    expect(
      await screen.findByText(/Chiffrement indisponible : définissez ZEROLOOT_MASTER_KEY_FILE.*ajouter ou vérifier un compte/),
    ).toBeInTheDocument();
    const form = within(addForm());
    expect(form.getByLabelText('Clé Web API Steam')).toBeDisabled();
    expect(form.getByRole('button', { name: 'Ajouter le compte' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Vérifier le compte Compte principal' })).toBeDisabled();
    expect(accountItem('Compte principal')).toBeInTheDocument();
  });

  it('starts a check (202) and refreshes the list', async () => {
    const fetchMock = await openSettings(routes({ [`POST ${A}/1/check`]: { status: 202, body: { status: 'queued' } } }));
    const before = callsTo(fetchMock, 'GET', A).length;
    await userEvent.click(await screen.findByRole('button', { name: 'Vérifier le compte Compte principal' }));
    expect(await screen.findByRole('status')).toHaveTextContent('Vérification lancée pour « Compte principal ».');
    expect(sentBody(callsTo(fetchMock, 'POST', `${A}/1/check`)[0]?.[1])).toEqual({});
    await waitFor(() => expect(callsTo(fetchMock, 'GET', A).length).toBeGreaterThan(before));
  });

  it('deletes an account after confirmation only', async () => {
    let deleted = false;
    const fetchMock = await openSettings(
      routes({
        [`DELETE ${A}/1`]: () => {
          deleted = true;
          return { status: 204 };
        },
        [`GET ${A}`]: () => ({ status: 200, body: deleted ? [] : [makeAccount()] }),
      }),
    );
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Supprimer le compte Compte principal' }));
    const dialog = screen.getByRole('alertdialog');
    expect(dialog).toHaveTextContent('Supprimer définitivement le compte « Compte principal »');
    await user.click(within(dialog).getByRole('button', { name: 'Annuler' }));
    expect(callsTo(fetchMock, 'DELETE', `${A}/1`)).toHaveLength(0);

    await user.click(screen.getByRole('button', { name: 'Supprimer le compte Compte principal' }));
    await user.click(screen.getByRole('button', { name: 'Confirmer la suppression' }));
    expect(await screen.findByRole('status')).toHaveTextContent('Compte « Compte principal » supprimé.');
    expect(callsTo(fetchMock, 'DELETE', `${A}/1`)).toHaveLength(1);
    expect(await screen.findByText('Aucun compte configuré.')).toBeInTheDocument();
  });

  it('toggles an account with a partial PATCH', async () => {
    const fetchMock = await openSettings(
      routes({ [`PATCH ${A}/1`]: { status: 200, body: makeAccount({ enabled: false }) } }),
    );
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Activer le compte Compte principal' }));
    expect(await screen.findByRole('status')).toHaveTextContent('Compte « Compte principal » désactivé.');
    expect(sentBody(callsTo(fetchMock, 'PATCH', `${A}/1`)[0]?.[1])).toEqual({ enabled: false });
  });

  it('saves the "skip owned offers" notification setting (PUT)', async () => {
    const fetchMock = await openSettings(
      routes({ [`PUT ${A}/settings`]: { status: 200, body: { notify_skip_owned: false } } }),
    );
    const checkbox = await screen.findByRole('checkbox', {
      name: 'Ne pas notifier les offres déjà possédées par tous les comptes concernés',
    });
    expect(checkbox).toBeChecked();
    await userEvent.click(checkbox);
    expect(await screen.findByRole('status')).toHaveTextContent('Réglage des notifications enregistré.');
    expect(sentBody(callsTo(fetchMock, 'PUT', `${A}/settings`)[0]?.[1])).toEqual({ notify_skip_owned: false });
    expect(checkbox).not.toBeChecked();
  });

  it('shows an error with retry when the accounts cannot be loaded', async () => {
    await openSettings(routes({ [`GET ${A}`]: { status: 500, body: { detail: 'Base verrouillée' } } }));
    expect(await screen.findByText(/Impossible de charger les comptes : Base verrouillée/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Recharger les comptes' })).toBeInTheDocument();
  });
});
