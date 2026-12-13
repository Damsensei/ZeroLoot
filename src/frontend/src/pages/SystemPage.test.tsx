import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { SystemInfo } from '../api/types';
import { STATUS_AUTHENTICATED, mockFetch, renderApp } from '../test/utils';

const INFO: SystemInfo = {
  name: 'ZeroLoot',
  version: '0.1.0',
  python_version: '3.12.8',
  database: { engine: 'sqlite', journal_mode: 'wal', revision: '0001_initial' },
  data_dir: '/data',
  data_dir_writable: true,
  master_key_configured: false,
  time: '2026-12-13T10:00:00+00:00',
};

function valueOf(label: string): string | null {
  const term = screen.getByText(label, { selector: 'dt' });
  return within(term.parentElement as HTMLElement).getByRole('definition').textContent;
}

describe('SystemPage', () => {
  it('renders the system information', async () => {
    mockFetch({
      'GET /api/v1/auth/status': { status: 200, body: STATUS_AUTHENTICATED },
      'GET /api/v1/system/info': { status: 200, body: INFO },
    });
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
    expect(valueOf('Heure du serveur')).toBe(new Date(INFO.time).toLocaleString('fr-FR'));
  });

  it('shows "aucune" when no schema revision is applied', async () => {
    mockFetch({
      'GET /api/v1/auth/status': { status: 200, body: STATUS_AUTHENTICATED },
      'GET /api/v1/system/info': { status: 200, body: { ...INFO, database: { ...INFO.database, revision: null } } },
    });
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
    mockFetch({
      'GET /api/v1/auth/status': { status: 200, body: STATUS_AUTHENTICATED },
      'GET /api/v1/system/info': async () => {
        if (calls++ > 0) return { status: 200, body: INFO };
        await firstReply;
        return { status: 500, body: { detail: 'Base indisponible' } };
      },
    });
    renderApp('/system');

    expect(await screen.findByText('Chargement des informations système…')).toBeInTheDocument();
    releaseFirst();
    expect(await screen.findByRole('alert')).toHaveTextContent('Base indisponible');

    await userEvent.click(screen.getByRole('button', { name: 'Réessayer' }));
    expect(await screen.findByText('Version', { selector: 'dt' })).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });
});
