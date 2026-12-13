import type { ConnectorState, OfferKind, OfferStatus, ScanStatus, ScanTrigger } from '../api/types';

export const CONNECTOR_STATE_LABELS: Record<ConnectorState, string> = {
  ok: 'OK',
  degraded: 'Dégradé',
  error: 'Erreur',
  unknown: 'Inconnu',
};

export const SCAN_STATUS_LABELS: Record<ScanStatus, string> = {
  running: 'En cours',
  ok: 'OK',
  degraded: 'Dégradé',
  error: 'Erreur',
};

export const SCAN_TRIGGER_LABELS: Record<ScanTrigger, string> = {
  scheduled: 'Planifié',
  manual: 'Manuel',
  startup: 'Démarrage',
};

export const KIND_LABELS: Record<OfferKind, string> = {
  game: 'Jeu',
  dlc: 'DLC',
};

export const OFFER_STATUS_LABELS: Record<OfferStatus, string> = {
  upcoming: 'À venir',
  active: 'Active',
  expired: 'Expirée',
};

/** Maps any state/status to a badge tone (CSS modifier). */
export function toneOf(value: ConnectorState | ScanStatus | OfferStatus): string {
  switch (value) {
    case 'ok':
    case 'active':
      return 'success';
    case 'degraded':
    case 'running':
    case 'upcoming':
      return 'warning';
    case 'error':
      return 'danger';
    default:
      return 'neutral';
  }
}
