import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { NotificationChannel } from '../api/types';
import {
  PLATFORMS,
  makeChannel,
  makeFakeWebhookUrl,
  makeNotification,
  makeNotificationSettings,
} from '../test/fixtures';
import { STATUS_AUTHENTICATED, mockFetch, renderApp, sentBody } from '../test/utils';
import { isValidWebhookUrl } from '../notifications/webhook';

const N = '/api/v1/notifications';
type Routes = Parameters<typeof mockFetch>[0];

function history(items = [makeNotification()], overrides: { total?: number; page?: number } = {}) {
  return { items, total: overrides.total ?? items.length, page: overrides.page ?? 1, page_size: 10 };
}

function routes(overrides: Routes = {}, channels: NotificationChannel[] = [makeChannel()]): Routes {
  return Object.assign(
    {
      'GET /api/v1/auth/status': { status: 200, body: STATUS_AUTHENTICATED },
      'GET /api/v1/platforms': { status: 200, body: { items: PLATFORMS } },
      [`GET ${N}/channels`]: { status: 200, body: channels },
      [`GET ${N}/settings`]: { status: 200, body: makeNotificationSettings() },
      [`GET ${N}/history`]: { status: 200, body: history() },
      'GET /api/v1/accounts': { status: 200, body: [] },
    },
    overrides,
  );
}

const channelItem = (name: string) =>
  within(screen.getByRole('list', { name: 'Canaux de notification' })).getByRole('listitem', { name });

async function openSettings(r: Routes) {
  const fetchMock = mockFetch(r);
  renderApp('/settings');
  await screen.findByRole('heading', { name: 'Notifications Discord' });
  return fetchMock;
}

function callsTo(fetchMock: ReturnType<typeof mockFetch>, method: string, path: string) {
  return fetchMock.mock.calls.filter(([url, init]) => url === path && (init?.method ?? 'GET') === method);
}

describe('webhook URL validation', () => {
  it('accepts discord.com and discordapp.com webhooks only', () => {
    expect(isValidWebhookUrl(makeFakeWebhookUrl())).toBe(true);
    expect(isValidWebhookUrl(makeFakeWebhookUrl('discordapp.com'))).toBe(true);
    expect(isValidWebhookUrl(makeFakeWebhookUrl('evil.example.test'))).toBe(false);
    expect(isValidWebhookUrl(makeFakeWebhookUrl().replace('https:', 'http:'))).toBe(false);
    expect(isValidWebhookUrl('https://discord.com/api/webhooks/')).toBe(false);
  });
});

describe('NotificationsSection', () => {
  it('lists channels with the masked webhook hint and replaces the placeholder', async () => {
    await openSettings(routes({}, [makeChannel(), makeChannel({ id: 2, name: 'Alertes', enabled: false })]));

    const item = await waitFor(() => channelItem('Salon jeux'));
    expect(within(item).getByText(makeChannel().webhook_hint)).toBeInTheDocument();
    expect(within(item).getByText(/Dernier envoi : jamais/)).toBeInTheDocument();
    expect(within(item).getByRole('checkbox', { name: 'Activer le canal Salon jeux' })).toBeChecked();
    expect(within(channelItem('Alertes')).getByRole('checkbox', { name: 'Activer le canal Alertes' })).not.toBeChecked();
    expect(screen.queryByText(/arriveront dans une prochaine phase/)).toBeNull();
    expect(screen.queryByText(/webhooks\/\d+\//)).toBeNull();
  });

  it('adds a channel: correct POST body, URL cleared and never displayed afterwards', async () => {
    const url = makeFakeWebhookUrl();
    let created = false;
    const fetchMock = await openSettings(
      routes({
        [`POST ${N}/channels`]: () => {
          created = true;
          return { status: 201, body: makeChannel({ id: 2, name: 'Nouveau' }) };
        },
        [`GET ${N}/channels`]: () => ({
          status: 200,
          body: created ? [makeChannel(), makeChannel({ id: 2, name: 'Nouveau' })] : [makeChannel()],
        }),
      }),
    );
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Ajouter un canal' }));
    const form = screen.getByRole('form', { name: 'Ajouter un canal Discord' });
    expect(within(form).getByText(/offres déjà connues au moment de l’ajout ne sont pas envoyées/)).toBeInTheDocument();
    await user.type(within(form).getByLabelText('Nom du canal'), 'Nouveau');
    const urlInput = within(form).getByLabelText('URL du webhook Discord');
    expect(urlInput).toHaveAttribute('autocomplete', 'off');
    await user.type(urlInput, url);
    await user.click(within(form).getByRole('checkbox', { name: 'Rappel H-6' }));
    await user.click(within(form).getByRole('checkbox', { name: 'Steam' }));
    await user.click(within(form).getByRole('checkbox', { name: 'DLC' }));
    await user.click(within(form).getByRole('button', { name: 'Ajouter le canal' }));

    expect(await screen.findByRole('status')).toHaveTextContent('Canal « Nouveau » ajouté.');
    const [post] = callsTo(fetchMock, 'POST', `${N}/channels`);
    expect(post?.[1]?.headers).toMatchObject({ 'Content-Type': 'application/json' });
    expect(sentBody(post?.[1])).toEqual({
      name: 'Nouveau',
      webhook_url: url,
      enabled: true,
      events: { new_offer: true, reminder_3d: false, reminder_1d: true, reminder_6h: true, weekly_summary: false },
      platforms: ['steam'],
      kinds: ['dlc'],
    });
    await waitFor(() => channelItem('Nouveau'));
    expect(screen.queryByRole('form', { name: 'Ajouter un canal Discord' })).toBeNull();
    expect(screen.queryByDisplayValue(url)).toBeNull();
    expect(document.body.innerHTML).not.toContain(url);

    // Re-opening the form starts from an empty URL field.
    await user.click(screen.getByRole('button', { name: 'Ajouter un canal' }));
    expect(screen.getByLabelText('URL du webhook Discord')).toHaveValue('');
  });

  it('edits without URL: no webhook_url in the PUT body', async () => {
    const fetchMock = await openSettings(
      routes({ [`PUT ${N}/channels/1`]: { status: 200, body: makeChannel({ name: 'Renommé' }) } }),
    );
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Modifier le canal Salon jeux' }));
    const form = screen.getByRole('form', { name: 'Modifier le canal « Salon jeux »' });
    const urlInput = within(form).getByLabelText('URL du webhook Discord');
    expect(urlInput).toHaveValue('');
    expect(urlInput).toHaveAttribute('placeholder', 'Laisser vide pour conserver l’URL actuelle');
    const nameInput = within(form).getByLabelText('Nom du canal');
    await user.clear(nameInput);
    await user.type(nameInput, 'Renommé');
    await user.click(within(form).getByRole('button', { name: 'Enregistrer les modifications' }));

    expect(await screen.findByRole('status')).toHaveTextContent('Canal « Renommé » mis à jour.');
    const [put] = callsTo(fetchMock, 'PUT', `${N}/channels/1`);
    const body = sentBody(put?.[1]) as Record<string, unknown>;
    expect(body).not.toHaveProperty('webhook_url');
    expect(body).toMatchObject({ name: 'Renommé', enabled: true, platforms: [], kinds: [] });
  });

  it('edits with a new URL: webhook_url is sent', async () => {
    const url = makeFakeWebhookUrl('discordapp.com');
    const fetchMock = await openSettings(routes({ [`PUT ${N}/channels/1`]: { status: 200, body: makeChannel() } }));
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Modifier le canal Salon jeux' }));
    await user.type(screen.getByLabelText('URL du webhook Discord'), url);
    await user.click(screen.getByRole('button', { name: 'Enregistrer les modifications' }));
    await screen.findByRole('status');
    const [put] = callsTo(fetchMock, 'PUT', `${N}/channels/1`);
    expect(sentBody(put?.[1])).toMatchObject({ webhook_url: url });
  });

  it('refuses an invalid URL client-side without calling the API', async () => {
    const fetchMock = await openSettings(routes());
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Ajouter un canal' }));
    await user.type(screen.getByLabelText('Nom du canal'), 'Test');
    await user.type(screen.getByLabelText('URL du webhook Discord'), makeFakeWebhookUrl('example.test'));
    await user.click(screen.getByRole('button', { name: 'Ajouter le canal' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('URL de webhook Discord invalide');
    expect(callsTo(fetchMock, 'POST', `${N}/channels`)).toHaveLength(0);
  });

  it('shows the 422 and 503 details from the server and clears the URL', async () => {
    let reply = { status: 422, body: { detail: 'URL de webhook Discord invalide' } };
    await openSettings(routes({ [`POST ${N}/channels`]: () => reply }));
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Ajouter un canal' }));
    await user.type(screen.getByLabelText('Nom du canal'), 'Test');
    await user.type(screen.getByLabelText('URL du webhook Discord'), makeFakeWebhookUrl());
    await user.click(screen.getByRole('button', { name: 'Ajouter le canal' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Impossible d’ajouter le canal : URL de webhook Discord invalide',
    );
    expect(screen.getByLabelText('URL du webhook Discord')).toHaveValue('');

    reply = { status: 503, body: { detail: 'Chiffrement indisponible : clé maîtresse absente ou invalide' } };
    await user.type(screen.getByLabelText('URL du webhook Discord'), makeFakeWebhookUrl());
    await user.click(screen.getByRole('button', { name: 'Ajouter le canal' }));
    expect(await screen.findByText(/Chiffrement indisponible : clé maîtresse absente ou invalide/)).toBeInTheDocument();
  });

  it('deletes a channel after confirmation only', async () => {
    let deleted = false;
    const fetchMock = await openSettings(
      routes({
        [`DELETE ${N}/channels/1`]: () => {
          deleted = true;
          return { status: 204 };
        },
        [`GET ${N}/channels`]: () => ({ status: 200, body: deleted ? [] : [makeChannel()] }),
      }),
    );
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Supprimer le canal Salon jeux' }));
    const dialog = screen.getByRole('alertdialog');
    expect(dialog).toHaveTextContent('Supprimer définitivement le canal « Salon jeux »');
    expect(within(dialog).getByRole('button', { name: 'Annuler' })).toHaveFocus();
    await user.click(within(dialog).getByRole('button', { name: 'Annuler' }));
    expect(callsTo(fetchMock, 'DELETE', `${N}/channels/1`)).toHaveLength(0);

    await user.click(screen.getByRole('button', { name: 'Supprimer le canal Salon jeux' }));
    await user.click(screen.getByRole('button', { name: 'Confirmer la suppression' }));
    expect(await screen.findByRole('status')).toHaveTextContent('Canal « Salon jeux » supprimé.');
    const [del] = callsTo(fetchMock, 'DELETE', `${N}/channels/1`);
    expect(sentBody(del?.[1])).toEqual({});
    expect(await screen.findByText(/Aucun canal configuré/)).toBeInTheDocument();
  });

  it('sends a test message (202) and refreshes the history', async () => {
    const fetchMock = await openSettings(
      routes({ [`POST ${N}/channels/1/test`]: { status: 202, body: { notification_id: 7 } } }),
    );
    const before = callsTo(fetchMock, 'GET', `${N}/history?page=1&page_size=10`).length;
    await userEvent.click(await screen.findByRole('button', { name: 'Tester le canal Salon jeux' }));
    expect(await screen.findByRole('status')).toHaveTextContent('Message de test mis en file d’envoi pour « Salon jeux ».');
    expect(sentBody(callsTo(fetchMock, 'POST', `${N}/channels/1/test`)[0]?.[1])).toEqual({});
    await waitFor(() =>
      expect(callsTo(fetchMock, 'GET', `${N}/history?page=1&page_size=10`).length).toBeGreaterThan(before),
    );
  });

  it('sends the current offers after confirmation (single summary message)', async () => {
    const fetchMock = await openSettings(
      routes({ [`POST ${N}/channels/1/send-current`]: { status: 202, body: { notification_id: 8, offers: 3 } } }),
    );
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Envoyer les offres en cours sur Salon jeux' }));
    expect(screen.getByRole('alertdialog')).toHaveTextContent('un seul message récapitulatif');
    expect(callsTo(fetchMock, 'POST', `${N}/channels/1/send-current`)).toHaveLength(0);
    await user.click(screen.getByRole('button', { name: 'Confirmer l’envoi' }));
    expect(await screen.findByRole('status')).toHaveTextContent('Récapitulatif des offres en cours (3 offres)');
    expect(callsTo(fetchMock, 'POST', `${N}/channels/1/send-current`)).toHaveLength(1);
  });

  it('toggles a channel with a partial PUT', async () => {
    const fetchMock = await openSettings(
      routes({ [`PUT ${N}/channels/1`]: { status: 200, body: makeChannel({ enabled: false }) } }),
    );
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Activer le canal Salon jeux' }));
    expect(await screen.findByRole('status')).toHaveTextContent('Canal « Salon jeux » désactivé.');
    expect(sentBody(callsTo(fetchMock, 'PUT', `${N}/channels/1`)[0]?.[1])).toEqual({ enabled: false });
  });

  it('explains a missing master key and disables add/test/send, list and history stay visible', async () => {
    await openSettings(
      routes({ [`GET ${N}/settings`]: { status: 200, body: makeNotificationSettings({ encryption_available: false }) } }),
    );
    expect(
      await screen.findByText(/Chiffrement indisponible : définissez ZEROLOOT_MASTER_KEY_FILE \(clé base64 de 32 octets\)/),
    ).toHaveTextContent('La découverte des offres continue de fonctionner.');
    expect(screen.getByRole('button', { name: 'Ajouter un canal' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Tester le canal Salon jeux' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Envoyer les offres en cours sur Salon jeux' })).toBeDisabled();
    expect(channelItem('Salon jeux')).toBeInTheDocument();
    expect(await screen.findByRole('table', { name: /Historique des envois/ })).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Modifier le canal Salon jeux' }));
    expect(screen.getByLabelText('URL du webhook Discord')).toBeDisabled();
  });

  it('shows the paginated history with translated types and statuses', async () => {
    const page1 = Array.from({ length: 10 }, (_, i) => makeNotification({ id: 20 - i }));
    const page2 = [
      makeNotification({
        id: 3,
        type: 'reminder_6h',
        status: 'failed',
        attempts: 5,
        error: 'HTTP 404',
        sent_at: null,
      }),
      makeNotification({ id: 2, type: 'current_offers', offer_id: null, offer_title: null, status: 'pending' }),
    ];
    const urls: string[] = [];
    await openSettings(
      routes({
        [`GET ${N}/history`]: (_init, url) => {
          urls.push(url);
          const page = Number(new URL(url, 'http://x').searchParams.get('page'));
          return { status: 200, body: history(page === 2 ? page2 : page1, { total: 12, page }) };
        },
      }),
    );
    expect(await screen.findByText('Page 1 sur 2')).toBeInTheDocument();
    const table = () => screen.getByRole('table', { name: /Historique des envois/ });
    expect(within(table()).getAllByRole('row')).toHaveLength(11);
    expect(within(table()).getAllByText('Nouvelle offre')).toHaveLength(10);
    expect(within(table()).getAllByText('Envoyée')).toHaveLength(10);
    expect(urls[0]).toBe(`${N}/history?page=1&page_size=10`);

    await userEvent.click(screen.getByRole('button', { name: 'Suivant' }));
    expect(await screen.findByText('Page 2 sur 2')).toBeInTheDocument();
    expect(urls[urls.length - 1]).toBe(`${N}/history?page=2&page_size=10`);
    expect(within(table()).getByText('Rappel H-6')).toBeInTheDocument();
    expect(within(table()).getByText('Échec')).toBeInTheDocument();
    expect(within(table()).getByText('HTTP 404')).toBeInTheDocument();
    expect(within(table()).getByText('Offres en cours')).toBeInTheDocument();
    expect(within(table()).getByText('En attente')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Suivant' })).toBeDisabled();

    const count = urls.length;
    await userEvent.click(screen.getByRole('button', { name: 'Rafraîchir l’historique' }));
    await waitFor(() => expect(urls.length).toBe(count + 1));
  });

  it('saves the weekly summary day and hour (PUT), time zone read-only', async () => {
    const fetchMock = await openSettings(
      routes({
        [`PUT ${N}/settings`]: {
          status: 200,
          body: makeNotificationSettings({ weekly_summary_day: 4, weekly_summary_hour: 18 }),
        },
      }),
    );
    const user = userEvent.setup();
    expect(await screen.findByLabelText('Fuseau horaire')).toHaveValue('Europe/Paris');
    expect(screen.getByLabelText('Fuseau horaire')).toHaveAttribute('readonly');
    expect(screen.getByLabelText('Jour')).toHaveValue('0');
    await user.selectOptions(screen.getByLabelText('Jour'), 'Vendredi');
    await user.selectOptions(screen.getByLabelText('Heure'), '18 h');
    await user.click(screen.getByRole('button', { name: 'Enregistrer' }));

    expect(await screen.findByRole('status')).toHaveTextContent('Réglages du résumé hebdomadaire enregistrés.');
    expect(sentBody(callsTo(fetchMock, 'PUT', `${N}/settings`)[0]?.[1])).toEqual({
      weekly_summary_day: 4,
      weekly_summary_hour: 18,
    });
  });

  it('shows an error with retry when the channels cannot be loaded', async () => {
    await openSettings(routes({ [`GET ${N}/channels`]: { status: 500, body: { detail: 'Base verrouillée' } } }));
    expect(await screen.findByText(/Impossible de charger les canaux de notification : Base verrouillée/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Recharger les canaux' })).toBeInTheDocument();
  });
});
