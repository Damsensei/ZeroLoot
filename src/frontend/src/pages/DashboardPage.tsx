import { useEffect, useState } from 'react';
import { Link } from 'react-router';
import { api } from '../api/client';
import type { OfferList, PlatformList, ScanList } from '../api/types';
import { Badge } from '../components/Badge';
import { ConnectorsTable } from '../components/ConnectorsTable';
import { SCAN_STATUS_LABELS, SCAN_TRIGGER_LABELS, toneOf } from '../components/labels';
import { errorMessage } from '../components/errors';
import { useNow } from '../components/useNow';
import { formatDateTime, offerCountdown } from '../format/time';

/** Each block loads independently so one failing endpoint does not hide the others. */
type Slot<T> = { kind: 'loading' } | { kind: 'error'; message: string } | { kind: 'ready'; data: T };

function useSlot<T>(load: () => Promise<T>): Slot<T> {
  const [slot, setSlot] = useState<Slot<T>>({ kind: 'loading' });
  useEffect(() => {
    let active = true;
    load().then(
      (data) => active && setSlot({ kind: 'ready', data }),
      (error: unknown) => active && setSlot({ kind: 'error', message: errorMessage(error) }),
    );
    return () => {
      active = false;
    };
  }, [load]);
  return slot;
}

const loadActiveOffers = () => api.getOffers({ status: 'active' });
const loadPlatforms = () => api.getPlatforms();
const loadLastScan = () => api.getScans(1, 0);

function SlotFallback({ slot }: { slot: Slot<unknown> }) {
  if (slot.kind === 'loading') return <p className="muted">Chargement…</p>;
  if (slot.kind === 'error') return <p className="alert alert-error">Indisponible : {slot.message}</p>;
  return null;
}

export function DashboardPage() {
  const offers = useSlot<OfferList>(loadActiveOffers);
  const platforms = useSlot<PlatformList>(loadPlatforms);
  const scans = useSlot<ScanList>(loadLastScan);
  const now = useNow();

  // Sorted by ends_at ascending with nulls last: the first dated offer ends first.
  const nextEnding = offers.kind === 'ready' ? offers.data.items.find((o) => o.ends_at) : undefined;
  const lastScan = scans.kind === 'ready' ? scans.data.items[0] : undefined;

  return (
    <section aria-labelledby="dashboard-title">
      <h1 id="dashboard-title">Tableau de bord</h1>
      <div className="grid">
        <article className="card stat" aria-labelledby="dash-active">
          <h2 id="dash-active">Offres actives</h2>
          {offers.kind === 'ready' ? (
            <>
              <p className="stat-value">{offers.data.total}</p>
              <Link to="/offers">Voir les offres</Link>
            </>
          ) : (
            <SlotFallback slot={offers} />
          )}
        </article>

        <article className="card stat" aria-labelledby="dash-next">
          <h2 id="dash-next">Prochaine fin</h2>
          {offers.kind === 'ready' ? (
            nextEnding ? (
              <>
                <p className="stat-title">{nextEnding.title}</p>
                <p className="muted">
                  {nextEnding.platform_name} ·{' '}
                  <time dateTime={nextEnding.ends_at ?? undefined}>{offerCountdown(nextEnding, now)}</time>
                </p>
              </>
            ) : (
              <p className="muted">Aucune offre active avec une date de fin connue.</p>
            )
          ) : (
            <SlotFallback slot={offers} />
          )}
        </article>

        <article className="card stat" aria-labelledby="dash-scan">
          <h2 id="dash-scan">Dernier scan</h2>
          {scans.kind === 'ready' ? (
            lastScan ? (
              <>
                <p className="stat-title">{formatDateTime(lastScan.started_at)}</p>
                <p>
                  <Badge tone={toneOf(lastScan.status)}>{SCAN_STATUS_LABELS[lastScan.status]}</Badge>{' '}
                  <span className="muted">
                    {lastScan.connector} · {SCAN_TRIGGER_LABELS[lastScan.trigger]}
                  </span>
                </p>
              </>
            ) : (
              <p className="stat-value">jamais</p>
            )
          ) : (
            <SlotFallback slot={scans} />
          )}
        </article>
      </div>

      <div className="card">
        <h2>État des connecteurs</h2>
        {platforms.kind === 'ready' ? (
          <ConnectorsTable platforms={platforms.data.items} />
        ) : (
          <SlotFallback slot={platforms} />
        )}
        <p>
          <Link to="/system">Historique des scans et scan manuel</Link>
        </p>
      </div>
    </section>
  );
}
