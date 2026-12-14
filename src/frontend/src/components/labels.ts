import type {
  ConnectorState,
  NotificationEvent,
  NotificationStatus,
  NotificationType,
  OfferKind,
  OfferStatus,
  ScanStatus,
  ScanTrigger,
} from '../api/types';

export const NOTIFICATION_EVENT_LABELS: Record<NotificationEvent, string> = {
  new_offer: 'Nouvelles offres',
  reminder_3d: 'Rappel J-3',
  reminder_1d: 'Rappel J-1',
  reminder_6h: 'Rappel H-6',
  weekly_summary: 'Résumé hebdomadaire',
};

export const NOTIFICATION_TYPE_LABELS: Record<NotificationType, string> = {
  new_offer: 'Nouvelle offre',
  reminder_3d: 'Rappel J-3',
  reminder_1d: 'Rappel J-1',
  reminder_6h: 'Rappel H-6',
  weekly_summary: 'Résumé hebdomadaire',
  current_offers: 'Offres en cours',
  test: 'Test',
};

export const NOTIFICATION_STATUS_LABELS: Record<NotificationStatus, string> = {
  pending: 'En attente',
  sent: 'Envoyée',
  failed: 'Échec',
};

export const NOTIFICATION_STATUS_TONES: Record<NotificationStatus, string> = {
  pending: 'warning',
  sent: 'success',
  failed: 'danger',
};

/** 0 = Monday … 6 = Sunday (backend convention). */
export const WEEKDAY_LABELS = ['Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi', 'Dimanche'];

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
