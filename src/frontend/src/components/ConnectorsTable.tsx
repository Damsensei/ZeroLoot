import type { Platform } from '../api/types';
import { formatDateTime } from '../format/time';
import { Badge } from './Badge';
import { CONNECTOR_STATE_LABELS, SCAN_STATUS_LABELS, toneOf } from './labels';

/** Connector health table, shared by the dashboard and the system page. */
export function ConnectorsTable({ platforms, detailed = false }: { platforms: Platform[]; detailed?: boolean }) {
  if (platforms.length === 0) {
    return <p className="muted">Aucun connecteur enregistré.</p>;
  }
  return (
    <table className="table">
      <caption className="visually-hidden">État des connecteurs</caption>
      <thead>
        <tr>
          <th scope="col">Plateforme</th>
          <th scope="col">État</th>
          <th scope="col">Offres actives</th>
          <th scope="col">Dernier scan</th>
          {detailed && <th scope="col">Dernier succès</th>}
          {detailed && <th scope="col">Message</th>}
        </tr>
      </thead>
      <tbody>
        {platforms.map((platform) => (
          <tr key={platform.slug}>
            <th scope="row">
              {platform.name}
              {!platform.enabled && <span className="muted"> (désactivé)</span>}
            </th>
            <td>
              <Badge tone={toneOf(platform.state)}>{CONNECTOR_STATE_LABELS[platform.state]}</Badge>
            </td>
            <td>{platform.active_offers}</td>
            <td>
              {platform.last_scan ? (
                <>
                  {formatDateTime(platform.last_scan.started_at)}{' '}
                  <Badge tone={toneOf(platform.last_scan.status)}>{SCAN_STATUS_LABELS[platform.last_scan.status]}</Badge>
                </>
              ) : (
                'jamais'
              )}
            </td>
            {detailed && <td>{formatDateTime(platform.last_success_at, 'jamais')}</td>}
            {detailed && <td>{platform.last_scan?.message ?? '—'}</td>}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
