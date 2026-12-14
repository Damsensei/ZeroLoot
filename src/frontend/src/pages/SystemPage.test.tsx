import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { ScanRun, SystemInfo } from '../api/types';
import { PLATFORMS, makeScan, scanList } from '../test/fixtures';
import { STATUS_AUTHENTICATED, type MockReply, mockFetch, renderApp, sentBody } from '../test/utils';

const INFO: SystemInfo = {
  name: 'ZeroLoot',
  version: '0.1.0',
  python_version: '3.12.8',
  database: { engine: 'sqlite', journal_mode: 'wal', revision: '0001_initial' },
  data_dir: '/data',
  data_dir_writable: true,
  master_key_configured: false,
  encryption_available: false,
  time: '2026-12-13T10:00:00+00:00',
};

type Routes = Parameters<typeof mockFetch>[0];

/** Authenticated routes with default discovery data, so the scans section does not interfere with the system info cases. */
function routes(overrides: Routes = {}): Routes {
  return Object.assign(
    {
      'GET /api/v1/auth/status': { status: 200, body: STATUS_AUTHENTICATED },
      'GET /api/v1/system/info': { status: 200, body: INFO },
      'GET /api/v1/platforms': { status: 200, body: { items: PLATFORMS } },
      'GET /api/v1/scans': { status: 200, body: scanList([makeScan()]) },
    },
    overrides,
  );
}

function valueOf(label: string): string | null {
  const term = screen.getByText(label, { selector: 'dt' });
  return within(term.parentElement as HTMLElement).getByRole('definition').textContent;
}

const historyTable = () => screen.getByRole('table', { name: /Historique des scans/ });

describe('SystemPage', () => {
  it('renders the system information', async () => {
    mockFetch(routes());
    renderApp('/system');

    expect(await screen.findByText('Version', { selector: 'dt' })).toBeInTheDocument();
    expect(valueOf('Application')).toBe('ZeroLoot');
    expect(valueOf('Version')).toBe('0.1.0');
    expect(valueOf('Python')).toBe('3.12.8');
    expect(valueOf('Base de données')).toBe('sqlite');
    expect(valueOf('Mode de journal')).toBe('wal');
    expect(valueOf('Révision du schéma')).toBe('0001_initial');
    expect(valueOf('Dossier de données')).toBe('/data');
    expect(valueOf('Dossier de données accessible en écriture')).toBe('Oui');
    expect(valueOf('Clé maîtresse configurée')).toBe('Non');
    expect(valueOf('Chiffrement des secrets disponible')).toBe('Non');
    expect(valueOf('Heure du serveur')).toBe(new Date(INFO.time).toLocaleString('fr-FR'));
  });

  it('shows "aucune" when no schema revision is applied', async () => {
    mockFetch(
      routes({
        'GET /api/v1/system/info': { status: 200, body: { ...INFO, database: { ...INFO.database, revision: null } } },
      }),
    );
    renderApp('/system');
    await screen.findByText('Version', { selector: 'dt' });
    expect(valueOf('Révision du schéma')).toBe('aucune');
  });

  it('shows a loading state then an error state with retry on failure', async () => {
    let calls = 0;
    let releaseFirst: () => void = () => {};
    const firstReply = new Promise<void>((resolve) => {
      releaseFirst = resolve;
    });
    mockFetch(
      routes({
        'GET /api/v1/system/info': async (): Promise<MockReply> => {
          if (calls++ > 0) return { status: 200, body: INFO };
          await firstReply;
          return { status: 500, body: { detail: 'Base indisponible' } };
        },
      }),
    );
    renderApp('/system');

    expect(await screen.findByText('Chargement des informations système…')).toBeInTheDocument();
    releaseFirst();
    expect(await screen.findByRole('alert')).toHaveTextContent('Base indisponible');

    await userEvent.click(screen.getByRole('button', { name: 'Réessayer' }));
    expect(await screen.findByText('Version', { selector: 'dt' })).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('shows connector states and the paginated scan history', async () => {
    const page1 = Array.from({ length: 10 }, (_, i) =>
      makeScan({ id: 30 - i, connector: i % 2 ? 'steam' : 'epic', offers_found: 1 }),
    );
    const page2 = [makeScan({ id: 5, connector: 'gog', trigger: 'startup', status: 'error', message: 'Timeout' })];
    const urls: string[] = [];
    mockFetch(
      routes({
        'GET /api/v1/scans': (_init, url) => {
          urls.push(url);
          const offset = Number(new URL(url, 'http://x').searchParams.get('offset'));
          return { status: 200, body: scanList(offset ? page2 : page1, { total: 11, offset }) };
        },
      }),
    );
    renderApp('/system');

    const connectors = await screen.findByRole('table', { name: 'État des connecteurs' });
    const steamRow = within(connectors).getByRole('row', { name: /Steam/ });
    expect(within(steamRow).getAllByText('Dégradé').length).toBeGreaterThan(0);
    expect(within(steamRow).getByText('HTTP 403')).toBeInTheDocument();
    expect(within(within(connectors).getByRole('row', { name: /GOG/ })).getByText('Inconnu')).toBeInTheDocument();

    expect(await screen.findByText('Page 1 sur 2')).toBeInTheDocument();
    expect(within(historyTable()).getAllByRole('row')).toHaveLength(11);
    expect(screen.getByRole('button', { name: 'Précédent' })).toBeDisabled();
    expect(urls[0]).toBe('/api/v1/scans?limit=10&offset=0');

    await userEvent.click(screen.getByRole('button', { name: 'Suivant' }));
    expect(await screen.findByText('Page 2 sur 2')).toBeInTheDocument();
    expect(urls[urls.length - 1]).toBe('/api/v1/scans?limit=10&offset=10');
    expect(within(historyTable()).getByText('Timeout')).toBeInTheDocument();
    expect(within(historyTable()).getByText('Démarrage')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Suivant' })).toBeDisabled();
  });

  it('starts a scan (202), disables the button and polls until the scan is finished', async () => {
    let scanRunning = false;
    let pollsBeforeEnd = 1;
    const posts: (RequestInit | undefined)[] = [];
    const runningRun: ScanRun = makeScan({
      id: 50,
      trigger: 'manual',
      status: 'running',
      finished_at: null,
      offers_found: 0,
    });
    mockFetch(
      routes({
        'POST /api/v1/scans': (init) => {
          posts.push(init);
          scanRunning = true;
          return { status: 202, body: { status: 'started' } };
        },
        'GET /api/v1/scans': () => {
          if (scanRunning && pollsBeforeEnd-- <= 0) scanRunning = false;
          if (scanRunning) return { status: 200, body: scanList([runningRun, makeScan()], { running: true }) };
          const done = posts.length
            ? [{ ...runningRun, status: 'ok' as const, finished_at: '2026-12-13T12:00:09Z', offers_found: 7 }]
            : [];
          return { status: 200, body: scanList([...done, makeScan()]) };
        },
      }),
    );
    renderApp('/system');

    const button = await screen.findByRole('button', { name: 'Scanner maintenant' });
    await screen.findByText('Page 1 sur 1');
    await userEvent.click(button);

    expect(posts).toHaveLength(1);
    expect(posts[0]?.headers).toMatchObject({ 'Content-Type': 'application/json' });
    expect(sentBody(posts[0])).toEqual({});
    expect(await screen.findByRole('status')).toHaveTextContent('Scan lancé');
    expect(await screen.findByRole('button', { name: 'Scan en cours…' })).toBeDisabled();
    expect(within(historyTable()).getByText('En cours')).toBeInTheDocument();

    // Light polling (3 s) picks up the end of the scan and re-enables the button.
    expect(await screen.findByRole('button', { name: 'Scanner maintenant' }, { timeout: 6000 })).toBeEnabled();
    expect(within(historyTable()).queryByText('En cours')).not.toBeInTheDocument();
    expect(within(historyTable()).getByText('7')).toBeInTheDocument();
  }, 10_000);

  it('explains a 409 when a scan is already running', async () => {
    mockFetch(routes({ 'POST /api/v1/scans': { status: 409, body: { detail: 'Un scan est déjà en cours.' } } }));
    renderApp('/system');

    await screen.findByText('Page 1 sur 1');
    await userEvent.click(screen.getByRole('button', { name: 'Scanner maintenant' }));

    expect(await screen.findByRole('status')).toHaveTextContent(
      'Un scan est déjà en cours, réessayez quand il sera terminé.',
    );
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole('button', { name: 'Scanner maintenant' })).toBeEnabled());
  });

  it('shows an error when starting the scan fails', async () => {
    mockFetch(routes({ 'POST /api/v1/scans': { status: 500, body: { detail: 'Planificateur arrêté' } } }));
    renderApp('/system');
    await screen.findByText('Page 1 sur 1');
    await userEvent.click(screen.getByRole('button', { name: 'Scanner maintenant' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Impossible de lancer le scan : Planificateur arrêté');
  });
});
