import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { Offer } from '../api/types';
import { PLATFORMS, makeOffer } from '../test/fixtures';
import { STATUS_AUTHENTICATED, mockFetch, renderApp } from '../test/utils';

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
});
