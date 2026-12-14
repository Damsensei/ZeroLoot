import { useCallback, useEffect, useState } from 'react';
import { ApiError, api } from '../api/client';
import type { SystemInfo } from '../api/types';
import { ScansSection } from './ScansSection';

type LoadState =
  | { kind: 'loading' }
  | { kind: 'error'; message: string }
  | { kind: 'ready'; info: SystemInfo };

async function loadInfo(): Promise<LoadState> {
  try {
    return { kind: 'ready', info: await api.systemInfo() };
  } catch (error) {
    return { kind: 'error', message: error instanceof ApiError ? error.message : 'Erreur inattendue.' };
  }
}

function formatTime(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString('fr-FR');
}

function yesNo(value: boolean): string {
  return value ? 'Oui' : 'Non';
}

export function SystemPage() {
  const [state, setState] = useState<LoadState>({ kind: 'loading' });

  useEffect(() => {
    let active = true;
    void loadInfo().then((next) => {
      if (active) setState(next);
    });
    return () => {
      active = false;
    };
  }, []);

  const reload = useCallback(async () => {
    setState({ kind: 'loading' });
    setState(await loadInfo());
  }, []);

  return (
    <section aria-labelledby="system-title">
      <h1 id="system-title">Système</h1>
      {state.kind === 'loading' && <p role="status">Chargement des informations système…</p>}
      {state.kind === 'error' && (
        <div className="card">
          <p role="alert" className="alert alert-error">
            Impossible de charger les informations système : {state.message}
          </p>
          <button type="button" className="button" onClick={() => void reload()}>
            Réessayer
          </button>
        </div>
      )}
      {state.kind === 'ready' && <SystemInfoView info={state.info} />}
      <ScansSection />
    </section>
  );
}

function SystemInfoView({ info }: { info: SystemInfo }) {
  const rows: [string, string][] = [
    ['Application', info.name],
    ['Version', info.version],
    ['Python', info.python_version],
    ['Base de données', info.database.engine],
    ['Mode de journal', info.database.journal_mode],
    ['Révision du schéma', info.database.revision ?? 'aucune'],
    ['Dossier de données', info.data_dir],
    ['Dossier de données accessible en écriture', yesNo(info.data_dir_writable)],
    ['Clé maîtresse configurée', yesNo(info.master_key_configured)],
    [
      'Chiffrement des secrets disponible',
      info.encryption_available === undefined ? 'inconnu' : yesNo(info.encryption_available),
    ],
    ['Heure du serveur', formatTime(info.time)],
  ];

  return (
    <div className="card">
      <dl className="info-list">
        {rows.map(([label, value]) => (
          <div key={label} className="info-row">
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
