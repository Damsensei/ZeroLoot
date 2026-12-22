import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { Offer } from '../api/types';
import { PLATFORMS, makeAccountOwnership, makeOffer } from '../test/fixtures';
import { STATUS_AUTHENTICATED, mockFetch, renderApp, sentBody } from '../test/utils';

const inDays = (days: number) => new Date(Date.now() + days * 86_400_000).toISOString();

const OFFERS: Offer[] = [
  makeOffer({ id: 1, title: 'Aventure Libre', ends_at: inDays(2), image_url: 'https://img.example.test/a.jpg' }),
  makeOffer({
    id: 2,
    platform: 'steam',
    platform_name: 'Steam',
    title: 'Pack Bonus',
    kind: 'dlc',
    url: 'https://store.example.test/app/2',
    ends_at: null,
  }),
  makeOffer({
    id: 3,
    platform: 'prime',
    platform_name: 'Prime Gaming',
    title: 'Jeu Abonné',
    ownership: 'subscription',
    license_platform: 'gog',
    status: 'upcoming',
    starts_at: inDays(1),
    ends_at: inDays(10),
  }),
];

function setup(offers: Offer[] = OFFERS) {
  const urls: string[] = [];
  const fetchMock = mockFetch({
    'GET /api/v1/auth/status': { status: 200, body: STATUS_AUTHENTICATED },
    'GET /api/v1/platforms': { status: 200, body: { items: PLATFORMS } },
    'GET /api/v1/offers': (_init, url) => {
      urls.push(url);
      return { status: 200, body: { items: offers, total: offers.length } };
    },
  });
  return { fetchMock, urls };
}

const lastParams = (urls: string[]) => new URL(urls[urls.length - 1], 'http://x').searchParams;

describe('OffersPage', () => {
  it('renders offer cards with badges, countdown, image and official link', async () => {
    const { urls } = setup();
    renderApp('/offers');

    const list = await screen.findByRole('list', { name: 'Offres gratuites détectées' });
    const cards = within(list).getAllByRole('article');
    expect(cards).toHaveLength(3);
    expect(lastParams(urls).get('status')).toBe('current');
    expect(lastParams(urls).get('sort')).toBe('ends_at');

    const first = within(cards[0]);
    expect(first.getByRole('heading', { name: 'Aventure Libre' })).toBeInTheDocument();
    expect(first.getByRole('img', { name: 'Aventure Libre' })).toHaveAttribute('src', 'https://img.example.test/a.jpg');
    expect(first.getByText('Epic Games Store')).toBeInTheDocument();
    expect(first.getByText('Jeu')).toBeInTheDocument();
    expect(first.getByText(/^se termine dans (1 j 23 h|2 j)$/)).toBeInTheDocument();
    const link = first.getByRole('link', { name: /Voir « Aventure Libre » sur Epic Games Store/ });
    expect(link).toHaveAttribute('href', 'https://store.example.test/p/jeu-exemple');
    expect(link).toHaveAttribute('target', '_blank');
    expect(link).toHaveAttribute('rel', 'noopener noreferrer');

    const second = within(cards[1]);
    expect(second.getByText('DLC')).toBeInTheDocument();
    expect(second.getByText('date de fin inconnue')).toBeInTheDocument();
    expect(second.queryByRole('img')).not.toBeInTheDocument();

    const third = within(cards[2]);
    expect(third.getByText('Abonnement')).toBeInTheDocument();
    expect(third.getByText('Licence : GOG')).toBeInTheDocument();
    expect(third.getByText(/^commence dans/)).toBeInTheDocument();
    expect(third.getByText('À venir')).toBeInTheDocument();
  });

  it('keeps showing offers and warns when a connector is degraded', async () => {
    setup();
    renderApp('/offers');
    await screen.findByRole('list', { name: 'Offres gratuites détectées' });
    expect(screen.getByText(/Connecteur\(s\) en difficulté : Steam \(dégradé\)/)).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Pack Bonus' })).toBeInTheDocument();
  });

  it('sends the selected filters to the API', async () => {
    const { urls } = setup();
    const user = userEvent.setup();
    renderApp('/offers');
    await screen.findByRole('list', { name: 'Offres gratuites détectées' });

    // Platform options come from /platforms.
    const platformSelect = screen.getByLabelText('Plateforme');
    await waitFor(() => expect(within(platformSelect).getByRole('option', { name: 'Steam' })).toBeInTheDocument());

    await user.selectOptions(screen.getByLabelText('Statut'), 'expired');
    await waitFor(() => expect(lastParams(urls).get('status')).toBe('expired'));
    await user.selectOptions(platformSelect, 'steam');
    await waitFor(() => expect(lastParams(urls).get('platform')).toBe('steam'));
    await user.selectOptions(screen.getByLabelText('Type'), 'dlc');
    await waitFor(() => expect(lastParams(urls).get('kind')).toBe('dlc'));
    await user.type(screen.getByLabelText('Recherche'), 'pack');
    await waitFor(() => expect(lastParams(urls).get('q')).toBe('pack'));
    expect(Object.fromEntries(lastParams(urls))).toEqual({
      status: 'expired',
      platform: 'steam',
      kind: 'dlc',
      q: 'pack',
      sort: 'ends_at',
    });
  });

  it('shows an explicit empty state', async () => {
    setup([]);
    renderApp('/offers');
    expect(await screen.findByText(/Aucune offre gratuite en cours ou à venir pour le moment/)).toBeInTheDocument();
    expect(screen.queryByRole('list', { name: 'Offres gratuites détectées' })).not.toBeInTheDocument();
  });

  it('shows an error state with retry', async () => {
    let calls = 0;
    mockFetch({
      'GET /api/v1/auth/status': { status: 200, body: STATUS_AUTHENTICATED },
      'GET /api/v1/platforms': { status: 500 },
      'GET /api/v1/offers': () =>
        calls++ === 0
          ? { status: 500, body: { detail: 'Base indisponible' } }
          : { status: 200, body: { items: OFFERS, total: 3 } },
    });
    renderApp('/offers');
    expect(await screen.findByRole('alert')).toHaveTextContent('Base indisponible');
    await userEvent.click(screen.getByRole('button', { name: 'Réessayer' }));
    expect(await screen.findByRole('heading', { name: 'Aventure Libre' })).toBeInTheDocument();
  });

  describe('ownership', () => {
    const own = (status: 'owned' | 'not_owned' | 'unknown', id = 1, label = 'Compte principal') =>
      makeAccountOwnership({ account_id: id, account_label: label, status });
    const OWNED_OFFERS: Offer[] = [
      makeOffer({ id: 1, title: 'Déjà Possédé', account_ownership: [own('owned'), own('owned', 2, 'Second')] }),
      makeOffer({ id: 2, title: 'Pas Possédé', account_ownership: [own('owned'), own('not_owned', 2, 'Second')] }),
      makeOffer({
        id: 3,
        title: 'Possession Inconnue',
        kind: 'dlc',
        account_ownership: [own('owned'), own('unknown', 2, 'Second')],
      }),
      makeOffer({ id: 4, title: 'Sans Compte', account_ownership: [] }),
    ];
    const card = (title: string) => screen.getByRole('article', { name: title });

    it('shows an aggregated badge with a per-account tooltip, none without account', async () => {
      setup(OWNED_OFFERS);
      renderApp('/offers');
      await screen.findByRole('list', { name: 'Offres gratuites détectées' });

      expect(within(card('Déjà Possédé')).getByText('Possédé')).toHaveAttribute(
        'title',
        'Compte principal : Possédé · Second : Possédé',
      );
      expect(within(card('Pas Possédé')).getByText('Non possédé')).toHaveAttribute(
        'title',
        'Compte principal : Possédé · Second : Non possédé',
      );
      expect(within(card('Possession Inconnue')).getByText('Inconnu')).toHaveAttribute(
        'title',
        'Compte principal : Possédé · Second : Inconnu',
      );
      const none = within(card('Sans Compte'));
      expect(none.queryByText('Possédé')).toBeNull();
      expect(none.queryByText('Non possédé')).toBeNull();
      expect(none.queryByText('Inconnu')).toBeNull();
    });

    it('shows no ownership badge when account_ownership is absent (older backend)', async () => {
      const legacy = makeOffer({ title: 'Ancien Backend', ownership: 'subscription' });
      delete legacy.account_ownership;
      setup([legacy]);
      renderApp('/offers');
      await screen.findByRole('list', { name: 'Offres gratuites détectées' });
      const c = within(card('Ancien Backend'));
      expect(c.getByText('Abonnement')).toBeInTheDocument();
      expect(c.queryByText('Possédé')).toBeNull();
      expect(c.queryByText('Non possédé')).toBeNull();
      expect(c.queryByText('Inconnu')).toBeNull();
    });

    it('hides offers owned by all accounts when the filter is checked, without a new request', async () => {
      const { urls } = setup(OWNED_OFFERS);
      const user = userEvent.setup();
      renderApp('/offers');
      const list = await screen.findByRole('list', { name: 'Offres gratuites détectées' });
      expect(within(list).getAllByRole('article')).toHaveLength(4);
      const requests = urls.length;

      await user.click(screen.getByRole('checkbox', { name: 'Masquer les offres possédées ou ignorées' }));
      expect(within(list).getAllByRole('article')).toHaveLength(3);
      expect(screen.queryByRole('heading', { name: 'Déjà Possédé' })).toBeNull();
      expect(screen.getByRole('heading', { name: 'Pas Possédé' })).toBeInTheDocument();
      expect(screen.getByRole('heading', { name: 'Possession Inconnue' })).toBeInTheDocument();
      expect(screen.getByRole('heading', { name: 'Sans Compte' })).toBeInTheDocument();
      expect(screen.getByText(/1 masquée car possédée ou ignorée/)).toBeInTheDocument();
      expect(urls).toHaveLength(requests);

      await user.click(screen.getByRole('checkbox', { name: 'Masquer les offres possédées ou ignorées' }));
      expect(within(list).getAllByRole('article')).toHaveLength(4);
    });

    it('explains when every offer is hidden because already owned', async () => {
      setup([OWNED_OFFERS[0]]);
      renderApp('/offers');
      await screen.findByRole('list', { name: 'Offres gratuites détectées' });
      await userEvent.click(screen.getByRole('checkbox', { name: 'Masquer les offres possédées ou ignorées' }));
      expect(screen.getByText('Toutes ces offres sont déjà possédées ou ignorées.')).toBeInTheDocument();
    });
  });

  describe('manual marks (D011)', () => {
    const findCard = async (title: string) => {
      const heading = await screen.findByRole('heading', { name: title });
      return heading.closest('article') as HTMLElement;
    };

    function setupMarks(offers: Offer[], reply: (body: unknown, url: string) => { status: number; body?: unknown }) {
      const calls: { url: string; body: unknown }[] = [];
      mockFetch({
        'GET /api/v1/auth/status': { status: 200, body: STATUS_AUTHENTICATED },
        'GET /api/v1/platforms': { status: 200, body: { items: PLATFORMS } },
        'GET /api/v1/offers': { status: 200, body: { items: offers, total: offers.length } },
        'PUT /api/v1/offers/7/mark': (init, url) => {
          const body = sentBody(init);
          calls.push({ url, body });
          return reply(body, url);
        },
      });
      return calls;
    }

    const accept = (body: unknown) => ({ status: 200, body: { id: 7, ...(body as object) } });

    it('marks an offer as already owned and shows the badge', async () => {
      const calls = setupMarks([makeOffer({ id: 7, title: 'Jeu Marqué' })], accept);
      const user = userEvent.setup();
      renderApp('/offers');
      const c = within(await findCard('Jeu Marqué'));
      await user.click(c.getByRole('button', { name: 'Marquer « Jeu Marqué » comme déjà possédée' }));
      expect(await c.findByText('Déjà possédée')).toBeInTheDocument();
      expect(calls).toEqual([{ url: '/api/v1/offers/7/mark', body: { mark: 'owned' } }]);
      expect(c.getByRole('button', { name: 'Retirer le marquage de « Jeu Marqué »' })).toBeInTheDocument();
      expect(c.queryByRole('button', { name: 'Ignorer « Jeu Marqué »' })).toBeNull();
    });

    it('ignores an offer, then clears the mark', async () => {
      const calls = setupMarks([makeOffer({ id: 7, title: 'Jeu Marqué' })], accept);
      const user = userEvent.setup();
      renderApp('/offers');
      const c = within(await findCard('Jeu Marqué'));
      await user.click(c.getByRole('button', { name: 'Ignorer « Jeu Marqué »' }));
      expect(await c.findByText('Ignorée')).toBeInTheDocument();
      await user.click(c.getByRole('button', { name: 'Retirer le marquage de « Jeu Marqué »' }));
      await waitFor(() => expect(c.queryByText('Ignorée')).toBeNull());
      expect(calls.map((call) => call.body)).toEqual([{ mark: 'ignored' }, { mark: null }]);
    });

    it('hides marked offers with the filter', async () => {
      setupMarks(
        [makeOffer({ id: 7, title: 'Jeu Ignoré', mark: 'ignored' }), makeOffer({ id: 8, title: 'Jeu Libre' })],
        accept,
      );
      const user = userEvent.setup();
      renderApp('/offers');
      const list = await screen.findByRole('list', { name: 'Offres gratuites détectées' });
      expect(within(list).getAllByRole('article')).toHaveLength(2);
      await user.click(screen.getByRole('checkbox', { name: 'Masquer les offres possédées ou ignorées' }));
      expect(within(list).getAllByRole('article')).toHaveLength(1);
      expect(screen.getByText(/1 masquée car possédée ou ignorée/)).toBeInTheDocument();
    });

    it('keeps the card unchanged and shows an error when the server refuses', async () => {
      setupMarks([makeOffer({ id: 7, title: 'Jeu Marqué' })], () => ({
        status: 404,
        body: { detail: 'Offre inconnue' },
      }));
      const user = userEvent.setup();
      renderApp('/offers');
      const c = within(await findCard('Jeu Marqué'));
      await user.click(c.getByRole('button', { name: 'Marquer « Jeu Marqué » comme déjà possédée' }));
      expect(await c.findByRole('alert')).toHaveTextContent('Offre inconnue');
      expect(c.queryByText('Déjà possédée')).toBeNull();
    });

    it('shows no mark buttons for an older backend without the field', async () => {
      const legacy = makeOffer({ id: 7, title: 'Ancien' });
      delete legacy.mark;
      setupMarks([legacy], accept);
      renderApp('/offers');
      const c = within(await findCard('Ancien'));
      expect(c.queryByRole('button', { name: /Ignorer/ })).toBeNull();
    });
  });
});
