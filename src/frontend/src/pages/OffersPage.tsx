import { useEffect, useId, useMemo, useState } from 'react';
import { aggregateOwnership, isOwnedByAll, offerAccountOwnership, ownershipTooltip } from '../accounts/ownership';
import { api } from '../api/client';
import type { Offer, OfferFilters, OfferKind, OfferStatusFilter, Platform } from '../api/types';
import { Badge } from '../components/Badge';
import {
  CONNECTOR_STATE_LABELS,
  KIND_LABELS,
  OFFER_STATUS_LABELS,
  OWNERSHIP_STATUS_LABELS,
  OWNERSHIP_STATUS_TONES,
  toneOf,
} from '../components/labels';
import { errorMessage } from '../components/errors';
import { useNow } from '../components/useNow';
import { offerCountdown } from '../format/time';

const STATUS_OPTIONS: { value: OfferStatusFilter; label: string }[] = [
  { value: 'current', label: 'En cours et à venir' },
  { value: 'active', label: 'En cours' },
  { value: 'upcoming', label: 'À venir' },
  { value: 'expired', label: 'Expirées' },
  { value: 'all', label: 'Toutes' },
];

/** Delay before a typed search is sent to the server. */
export const SEARCH_DEBOUNCE_MS = 300;

type Result =
  | { key: string; kind: 'ready'; items: Offer[]; total: number }
  | { key: string; kind: 'error'; message: string };

export function OffersPage() {
  const ids = useId();
  const [status, setStatus] = useState<OfferStatusFilter>('current');
  const [platform, setPlatform] = useState('');
  const [kind, setKind] = useState<OfferKind | ''>('');
  const [search, setSearch] = useState('');
  const [hideOwned, setHideOwned] = useState(false);
  const [query, setQuery] = useState('');
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<Result | null>(null);
  const [platforms, setPlatforms] = useState<Platform[]>([]);
  const now = useNow();

  // Debounce the free-text search.
  useEffect(() => {
    const id = window.setTimeout(() => setQuery(search.trim()), SEARCH_DEBOUNCE_MS);
    return () => window.clearTimeout(id);
  }, [search]);

  // Platform list for the filter and the connector warning; a failure here never hides offers.
  useEffect(() => {
    let active = true;
    api.getPlatforms().then(
      (list) => active && setPlatforms(list.items),
      () => undefined,
    );
    return () => {
      active = false;
    };
  }, []);

  const filters: OfferFilters = useMemo(
    () => ({ status, platform: platform || undefined, kind: kind || undefined, q: query || undefined }),
    [status, platform, kind, query],
  );
  const key = `${JSON.stringify(filters)}#${attempt}`;

  useEffect(() => {
    let active = true;
    api.getOffers(filters).then(
      (list) => active && setResult({ key, kind: 'ready', items: list.items, total: list.total }),
      (error: unknown) => active && setResult({ key, kind: 'error', message: errorMessage(error) }),
    );
    return () => {
      active = false;
    };
  }, [filters, key]);

  const loading = result?.key !== key;
  const platformNames = useMemo(() => new Map(platforms.map((p) => [p.slug, p.name])), [platforms]);
  const troubled = platforms.filter((p) => p.enabled && (p.state === 'degraded' || p.state === 'error'));
  const filtered = Boolean(platform || kind || query) || status !== 'current';
  // Client-side only: offers owned by every account are hidden; not owned / unknown ones stay visible.
  const items = result?.kind === 'ready' ? result.items : [];
  const visible = hideOwned ? items.filter((offer) => !isOwnedByAll(offer)) : items;
  const hiddenCount = items.length - visible.length;

  return (
    <section aria-labelledby="offers-title">
      <h1 id="offers-title">Offres</h1>

      <form className="card filters" role="search" aria-label="Filtrer les offres" onSubmit={(e) => e.preventDefault()}>
        <div className="field">
          <label htmlFor={`${ids}-status`}>Statut</label>
          <select id={`${ids}-status`} value={status} onChange={(e) => setStatus(e.target.value as OfferStatusFilter)}>
            {STATUS_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor={`${ids}-platform`}>Plateforme</label>
          <select id={`${ids}-platform`} value={platform} onChange={(e) => setPlatform(e.target.value)}>
            <option value="">Toutes</option>
            {platforms.map((p) => (
              <option key={p.slug} value={p.slug}>
                {p.name}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor={`${ids}-kind`}>Type</label>
          <select id={`${ids}-kind`} value={kind} onChange={(e) => setKind(e.target.value as OfferKind | '')}>
            <option value="">Tous</option>
            <option value="game">Jeu</option>
            <option value="dlc">DLC</option>
          </select>
        </div>
        <div className="field field-grow">
          <label htmlFor={`${ids}-q`}>Recherche</label>
          <input
            id={`${ids}-q`}
            type="search"
            value={search}
            placeholder="Titre du jeu ou du DLC"
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <label className="radio">
          <input type="checkbox" checked={hideOwned} onChange={(e) => setHideOwned(e.target.checked)} />
          Masquer les offres possédées
        </label>
      </form>

      {troubled.length > 0 && (
        <p className="alert alert-warning">
          Connecteur(s) en difficulté :{' '}
          {troubled.map((p) => `${p.name} (${CONNECTOR_STATE_LABELS[p.state].toLowerCase()})`).join(', ')}. Les offres
          déjà détectées restent affichées, mais la liste peut être incomplète.
        </p>
      )}

      {loading && <p role="status">Chargement des offres…</p>}

      {!loading && result?.kind === 'error' && (
        <div className="card">
          <p role="alert" className="alert alert-error">
            Impossible de charger les offres : {result.message}
          </p>
          <button type="button" className="button" onClick={() => setAttempt((n) => n + 1)}>
            Réessayer
          </button>
        </div>
      )}

      {!loading && result?.kind === 'ready' && (
        <>
          <p className="muted" aria-live="polite">
            {result.total} offre{result.total > 1 ? 's' : ''}
            {hiddenCount > 0 &&
              ` (${hiddenCount} masquée${hiddenCount > 1 ? 's' : ''} car déjà possédée${hiddenCount > 1 ? 's' : ''})`}
          </p>
          {result.items.length > 0 && visible.length === 0 ? (
            <div className="card empty">Toutes ces offres sont déjà possédées par vos comptes.</div>
          ) : result.items.length === 0 ? (
            <div className="card empty">
              {filtered
                ? 'Aucune offre ne correspond à ces filtres.'
                : 'Aucune offre gratuite en cours ou à venir pour le moment. Les plateformes sont analysées régulièrement.'}
            </div>
          ) : (
            <ul className="offer-grid" aria-label="Offres gratuites détectées">
              {visible.map((offer) => (
                <li key={offer.id}>
                  <OfferCard offer={offer} now={now} platformNames={platformNames} />
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  );
}

interface OfferCardProps {
  offer: Offer;
  now: Date;
  platformNames: Map<string, string>;
}

export function OfferCard({ offer, now, platformNames }: OfferCardProps) {
  const titleId = useId();
  const accountOwnership = offerAccountOwnership(offer);
  const owned = aggregateOwnership(accountOwnership);
  const deadline = offer.status === 'upcoming' ? offer.starts_at : offer.ends_at;
  return (
    <article className="card offer-card" aria-labelledby={titleId}>
      {offer.image_url && <img className="offer-image" src={offer.image_url} alt={offer.title} loading="lazy" />}
      <div className="offer-body">
        <h2 id={titleId} className="offer-title">
          {offer.title}
        </h2>
        <div className="badges">
          <Badge tone="info">{offer.platform_name}</Badge>
          <Badge tone="accent">{KIND_LABELS[offer.kind]}</Badge>
          <Badge tone={toneOf(offer.status)}>{OFFER_STATUS_LABELS[offer.status]}</Badge>
          {offer.ownership === 'subscription' && (
            <Badge tone="warning" title="Accès lié à un abonnement, pas une licence permanente">
              Abonnement
            </Badge>
          )}
          {owned && (
            <Badge tone={OWNERSHIP_STATUS_TONES[owned]} title={ownershipTooltip(accountOwnership)}>
              {OWNERSHIP_STATUS_LABELS[owned]}
            </Badge>
          )}
          {offer.license_platform && offer.license_platform !== offer.platform && (
            <Badge tone="neutral">Licence : {platformNames.get(offer.license_platform) ?? offer.license_platform}</Badge>
          )}
        </div>
        <p className="offer-countdown">
          {deadline ? <time dateTime={deadline}>{offerCountdown(offer, now)}</time> : offerCountdown(offer, now)}
        </p>
        <a
          className="button button-primary offer-link"
          href={offer.url}
          target="_blank"
          rel="noopener noreferrer"
          aria-label={`Voir « ${offer.title} » sur ${offer.platform_name} (nouvel onglet)`}
        >
          Voir l’offre officielle
        </a>
      </div>
    </article>
  );
}
