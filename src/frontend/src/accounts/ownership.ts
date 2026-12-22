import type { AccountOwnership, Offer, OwnershipStatus } from '../api/types';
import { OWNERSHIP_STATUS_LABELS } from '../components/labels';

/** Per-account ownership of an offer (`account_ownership`); missing = no account = empty list. */
export function offerAccountOwnership(offer: Offer): AccountOwnership[] {
  return Array.isArray(offer.account_ownership) ? offer.account_ownership : [];
}

/**
 * Aggregated status over all accounts: owned only when every account owns it, not owned as soon as one
 * account does not, unknown otherwise. `null` when there is no account (no badge).
 */
export function aggregateOwnership(entries: AccountOwnership[]): OwnershipStatus | null {
  if (entries.length === 0) return null;
  if (entries.every((e) => e.status === 'owned')) return 'owned';
  if (entries.some((e) => e.status === 'not_owned')) return 'not_owned';
  return 'unknown';
}

/** Tooltip listing each account and its status. */
export function ownershipTooltip(entries: AccountOwnership[]): string {
  return entries.map((e) => `${e.account_label} : ${OWNERSHIP_STATUS_LABELS[e.status]}`).join(' · ');
}

export function isOwnedByAll(offer: Offer): boolean {
  return aggregateOwnership(offerAccountOwnership(offer)) === 'owned';
}

/** Hidden by the offers filter: owned by every account, or marked by hand (D011). */
export function isSettled(offer: Offer): boolean {
  return Boolean(offer.mark) || isOwnedByAll(offer);
}
