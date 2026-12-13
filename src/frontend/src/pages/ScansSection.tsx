import { useEffect, useState } from 'react';
import { ApiError, api } from '../api/client';
import type { Platform, ScanList } from '../api/types';
import { Badge } from '../components/Badge';
import { ConnectorsTable } from '../components/ConnectorsTable';
import { SCAN_STATUS_LABELS, SCAN_TRIGGER_LABELS, toneOf } from '../components/labels';
import { errorMessage } from '../components/errors';
import { formatDateTime } from '../format/time';

export const SCANS_PAGE_SIZE = 10;
/** Light polling interval while a scan is running. */
export const SCAN_POLL_MS = 3_000;

type Data = { scans: ScanList; platforms: Platform[] | null };
type Feedback = { tone: 'info' | 'error'; text: string } | null;

/** Connector health, paginated scan history and manual scan trigger (system page). */
export function ScansSection() {
  const [offset, setOffset] = useState(0);
  const [tick, setTick] = useState(0);
  const [data, setData] = useState<Data | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [feedback, setFeedback] = useState<Feedback>(null);

  useEffect(() => {
    let active = true;
    Promise.all([api.getScans(SCANS_PAGE_SIZE, offset), api.getPlatforms().catch(() => null)]).then(
      ([scans, platforms]) => {
        if (!active) return;
        setData((prev) => ({ scans, platforms: platforms?.items ?? prev?.platforms ?? null }));
        setLoadError(null);
        setStarting(false);
      },
      (error: unknown) => {
        if (!active) return;
        setLoadError(errorMessage(error));
        setStarting(false);
      },
    );
    return () => {
      active = false;
    };
  }, [offset, tick]);

  const running = data?.scans.running ?? false;

  // Poll while a scan is running; stops by itself once the server reports running=false.
  useEffect(() => {
    if (!running) return;
    const id = window.setTimeout(() => setTick((n) => n + 1), SCAN_POLL_MS);
    return () => window.clearTimeout(id);
  }, [running, tick]);

  async function handleScan() {
    setFeedback(null);
    setStarting(true);
    try {
      await api.startScan();
      setFeedback({ tone: 'info', text: 'Scan lancé. L’historique se met à jour automatiquement.' });
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        setFeedback({ tone: 'info', text: `Un scan est déjà en cours, réessayez quand il sera terminé. (${error.message})` });
      } else {
        setFeedback({ tone: 'error', text: `Impossible de lancer le scan : ${errorMessage(error)}` });
      }
    }
    // Refresh history and connector state in every case (202: new run; 409: show the running one).
    setTick((n) => n + 1);
  }

  const total = data?.scans.total ?? 0;
  const page = Math.floor(offset / SCANS_PAGE_SIZE) + 1;
  const pages = Math.max(1, Math.ceil(total / SCANS_PAGE_SIZE));

  return (
    <>
      <div className="card" aria-labelledby="connectors-title">
        <div className="card-header">
          <h2 id="connectors-title">Connecteurs</h2>
          <button
            type="button"
            className="button button-primary"
            disabled={starting || running}
            onClick={() => void handleScan()}
          >
            {running ? 'Scan en cours…' : 'Scanner maintenant'}
          </button>
        </div>
        {feedback && (
          <p role={feedback.tone === 'error' ? 'alert' : 'status'} className={`alert alert-${feedback.tone}`}>
            {feedback.text}
          </p>
        )}
        {data?.platforms ? (
          <ConnectorsTable platforms={data.platforms} detailed />
        ) : (
          !loadError && <p className="muted">Chargement des connecteurs…</p>
        )}
      </div>

      <div className="card" aria-labelledby="scans-title">
        <h2 id="scans-title">Historique des scans</h2>
        {loadError && (
          <div>
            <p role="alert" className="alert alert-error">
              Impossible de charger l’historique des scans : {loadError}
            </p>
            <button type="button" className="button" onClick={() => setTick((n) => n + 1)}>
              Recharger l’historique
            </button>
          </div>
        )}
        {!data && !loadError && <p role="status">Chargement de l’historique des scans…</p>}
        {data &&
          (data.scans.items.length === 0 ? (
            <p className="muted">Aucun scan effectué pour le moment.</p>
          ) : (
            <>
              <table className="table">
                <caption className="visually-hidden">Historique des scans, du plus récent au plus ancien</caption>
                <thead>
                  <tr>
                    <th scope="col">Début</th>
                    <th scope="col">Connecteur</th>
                    <th scope="col">Déclencheur</th>
                    <th scope="col">Statut</th>
                    <th scope="col">Offres</th>
                    <th scope="col">Fin</th>
                    <th scope="col">Message</th>
                  </tr>
                </thead>
                <tbody>
                  {data.scans.items.map((run) => (
                    <tr key={run.id}>
                      <td>{formatDateTime(run.started_at)}</td>
                      <td>{run.connector}</td>
                      <td>{SCAN_TRIGGER_LABELS[run.trigger]}</td>
                      <td>
                        <Badge tone={toneOf(run.status)}>{SCAN_STATUS_LABELS[run.status]}</Badge>
                      </td>
                      <td>{run.offers_found}</td>
                      <td>{formatDateTime(run.finished_at)}</td>
                      <td>{run.message ?? '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <nav className="pagination" aria-label="Pagination de l’historique des scans">
                <button
                  type="button"
                  className="button"
                  disabled={offset === 0}
                  onClick={() => setOffset(Math.max(0, offset - SCANS_PAGE_SIZE))}
                >
                  Précédent
                </button>
                <span>
                  Page {page} sur {pages}
                </span>
                <button
                  type="button"
                  className="button"
                  disabled={offset + SCANS_PAGE_SIZE >= total}
                  onClick={() => setOffset(offset + SCANS_PAGE_SIZE)}
                >
                  Suivant
                </button>
              </nav>
            </>
          ))}
      </div>
    </>
  );
}
