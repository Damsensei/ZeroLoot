import { useEffect, useState } from 'react';
import { api } from '../api/client';
import type { NotificationHistory as History } from '../api/types';
import { Badge } from '../components/Badge';
import { errorMessage } from '../components/errors';
import {
  NOTIFICATION_STATUS_LABELS,
  NOTIFICATION_STATUS_TONES,
  NOTIFICATION_TYPE_LABELS,
} from '../components/labels';
import { formatDateTime } from '../format/time';

export const HISTORY_PAGE_SIZE = 10;

/** Paginated delivery history of Discord notifications. `refreshKey` forces a reload from the parent. */
export function NotificationHistory({ refreshKey }: { refreshKey: number }) {
  const [page, setPage] = useState(1);
  const [tick, setTick] = useState(0);
  const [history, setHistory] = useState<History | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api.getNotificationHistory(page, HISTORY_PAGE_SIZE).then(
      (data) => {
        if (!active) return;
        setHistory(data);
        setError(null);
      },
      (err: unknown) => {
        if (active) setError(errorMessage(err));
      },
    );
    return () => {
      active = false;
    };
  }, [page, tick, refreshKey]);

  const total = history?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / HISTORY_PAGE_SIZE));

  return (
    <div className="subsection" aria-labelledby="notif-history-title">
      <div className="card-header">
        <h3 id="notif-history-title">Historique des envois</h3>
        <button type="button" className="button" onClick={() => setTick((n) => n + 1)}>
          Rafraîchir l’historique
        </button>
      </div>
      {error && (
        <p role="alert" className="alert alert-error">
          Impossible de charger l’historique des envois : {error}
        </p>
      )}
      {!history && !error && <p className="muted">Chargement de l’historique des envois…</p>}
      {history &&
        (history.items.length === 0 ? (
          <p className="muted">Aucune notification envoyée pour le moment.</p>
        ) : (
          <>
            <div className="table-scroll">
              <table className="table">
                <caption className="visually-hidden">Historique des envois de notifications, du plus récent au plus ancien</caption>
                <thead>
                  <tr>
                    <th scope="col">Date</th>
                    <th scope="col">Canal</th>
                    <th scope="col">Type</th>
                    <th scope="col">Offre</th>
                    <th scope="col">Statut</th>
                    <th scope="col">Tentatives</th>
                    <th scope="col">Erreur</th>
                  </tr>
                </thead>
                <tbody>
                  {history.items.map((item) => (
                    <tr key={item.id}>
                      <td>{formatDateTime(item.sent_at ?? item.created_at)}</td>
                      <td>{item.channel_name}</td>
                      <td>{NOTIFICATION_TYPE_LABELS[item.type] ?? item.type}</td>
                      <td>{item.offer_title ?? '—'}</td>
                      <td>
                        <Badge
                          tone={NOTIFICATION_STATUS_TONES[item.status] ?? 'neutral'}
                          title={
                            item.status === 'pending' && item.next_attempt_at
                              ? `Prochain essai : ${formatDateTime(item.next_attempt_at)}`
                              : undefined
                          }
                        >
                          {NOTIFICATION_STATUS_LABELS[item.status] ?? item.status}
                        </Badge>
                      </td>
                      <td>{item.attempts}</td>
                      <td>{item.error ?? '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <nav className="pagination" aria-label="Pagination de l’historique des envois">
              <button type="button" className="button" disabled={page <= 1} onClick={() => setPage(page - 1)}>
                Précédent
              </button>
              <span>
                Page {page} sur {pages}
              </span>
              <button type="button" className="button" disabled={page >= pages} onClick={() => setPage(page + 1)}>
                Suivant
              </button>
            </nav>
          </>
        ))}
    </div>
  );
}
