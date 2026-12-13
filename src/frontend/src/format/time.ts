import type { Offer } from '../api/types';

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

/** Parses an ISO 8601 date; returns null when missing or invalid. */
export function parseDate(iso: string | null | undefined): Date | null {
  if (!iso) return null;
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? null : date;
}

/** Formats a date for display (fr-FR, local time zone); falls back to the raw value when invalid. */
export function formatDateTime(iso: string | null | undefined, fallback = '—'): string {
  if (!iso) return fallback;
  const date = parseDate(iso);
  return date ? date.toLocaleString('fr-FR') : iso;
}

/**
 * Formats a positive duration with its two most significant units, French abbreviations:
 * "2 j 4 h", "3 h 12 min", "45 min", "moins d’une minute". Values are truncated (never rounded up).
 */
export function formatDuration(ms: number): string {
  if (ms < MINUTE) return 'moins d’une minute';
  const days = Math.floor(ms / DAY);
  const hours = Math.floor((ms % DAY) / HOUR);
  const minutes = Math.floor((ms % HOUR) / MINUTE);
  if (days > 0) return hours > 0 ? `${days} j ${hours} h` : `${days} j`;
  if (hours > 0) return minutes > 0 ? `${hours} h ${minutes} min` : `${hours} h`;
  return `${minutes} min`;
}

type CountdownOffer = Pick<Offer, 'status' | 'starts_at' | 'ends_at'>;

/**
 * Human-readable countdown for an offer at instant `now`.
 * Uses the dates first (the server status may be a few minutes stale), the status as a tie-breaker.
 */
export function offerCountdown(offer: CountdownOffer, now: Date): string {
  const start = parseDate(offer.starts_at);
  const end = parseDate(offer.ends_at);
  const t = now.getTime();

  if (end && end.getTime() <= t) return 'terminée';
  if (offer.status === 'expired') return 'terminée';
  if (start && start.getTime() > t) return `commence dans ${formatDuration(start.getTime() - t)}`;
  if (offer.status === 'upcoming' && !start) return 'date de début inconnue';
  if (!end) return 'date de fin inconnue';
  return `se termine dans ${formatDuration(end.getTime() - t)}`;
}
