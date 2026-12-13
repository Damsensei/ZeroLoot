import { screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { PLATFORMS, makeOffer, makeScan, scanList } from '../test/fixtures';
import { STATUS_AUTHENTICATED, mockFetch, renderApp } from '../test/utils';

const inHours = (h: number) => new Date(Date.now() + h * 3_600_000).toISOString();

function card(title: string): HTMLElement {
  return screen.getByRole('heading', { name: title }).closest('article') as HTMLElement;
}

describe('DashboardPage', () => {
  it('shows active offers, next ending offer, connectors and last scan', async () => {
    const fetchMock = mockFetch({
      'GET /api/v1/auth/status': { status: 200, body: STATUS_AUTHENTICATED },
      'GET /api/v1/offers': {
        status: 200,
        body: {
          items: [
            makeOffer({ id: 1, title: 'Fin Proche', ends_at: inHours(5.5) }),
            makeOffer({ id: 2, title: 'Sans Fin', ends_at: null }),
          ],
          total: 2,
        },
      },
      'GET /api/v1/platforms': { status: 200, body: { items: PLATFORMS } },
      'GET /api/v1/scans': {
        status: 200,
        body: scanList([makeScan({ id: 9, connector: 'gog', status: 'degraded', trigger: 'manual' })], { total: 42 }),
      },
    });
    renderApp('/');
    await screen.findByRole('heading', { name: 'Tableau de bord' });

    expect(await within(card('Offres actives')).findByText('2')).toBeInTheDocument();
    expect(within(card('Prochaine fin')).getByText('Fin Proche')).toBeInTheDocument();
    expect(within(card('Prochaine fin')).getByText(/se termine dans 5 h (29|30) min/)).toBeInTheDocument();

    const scan = within(card('Dernier scan'));
    expect(await scan.findByText(new Date('2026-12-13T09:00:00Z').toLocaleString('fr-FR'))).toBeInTheDocument();
    expect(scan.getByText('Dégradé')).toBeInTheDocument();
    expect(scan.getByText(/gog · Manuel/)).toBeInTheDocument();

    const table = await screen.findByRole('table', { name: 'État des connecteurs' });
    const rows = within(table).getAllByRole('row');
    expect(within(rows[1]).getAllByText('OK').length).toBeGreaterThan(0);
    expect(within(rows[2]).getByText('Steam')).toBeInTheDocument();
    expect(within(rows[2]).getAllByText('Dégradé').length).toBeGreaterThan(0);
    expect(within(rows[3]).getByText('Inconnu')).toBeInTheDocument();
    expect(within(rows[3]).getByText('jamais')).toBeInTheDocument();

    const urls = fetchMock.mock.calls.map(([url]) => String(url));
    expect(urls).toContain('/api/v1/offers?status=active&sort=ends_at');
    expect(urls).toContain('/api/v1/scans?limit=1&offset=0');
  });

  it('handles an empty installation and isolates failing blocks', async () => {
    mockFetch({
      'GET /api/v1/auth/status': { status: 200, body: STATUS_AUTHENTICATED },
      'GET /api/v1/offers': { status: 200, body: { items: [], total: 0 } },
      'GET /api/v1/platforms': { status: 500, body: { detail: 'Panne' } },
      'GET /api/v1/scans': { status: 200, body: scanList([]) },
    });
    renderApp('/');
    await screen.findByRole('heading', { name: 'Tableau de bord' });
    expect(await within(card('Offres actives')).findByText('0')).toBeInTheDocument();
    expect(within(card('Prochaine fin')).getByText(/Aucune offre active/)).toBeInTheDocument();
    expect(await within(card('Dernier scan')).findByText('jamais')).toBeInTheDocument();
    expect(await screen.findByText('Indisponible : Panne')).toBeInTheDocument();
  });
});
