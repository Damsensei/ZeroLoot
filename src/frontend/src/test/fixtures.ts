import type {
  Account,
  AccountOwnership,
  NotificationChannel,
  NotificationRecord,
  NotificationSettings,
  Offer,
  Platform,
  ScanList,
  ScanRun,
} from '../api/types';

/** Fictional test data matching the phase 3 API contract (no real store data). */
export function makeOffer(overrides: Partial<Offer> = {}): Offer {
  return {
    id: 1,
    platform: 'epic',
    platform_name: 'Epic Games Store',
    external_id: 'epic-1',
    title: 'Jeu Exemple',
    kind: 'game',
    ownership: 'permanent',
    license_platform: 'epic',
    url: 'https://store.example.test/p/jeu-exemple',
    image_url: null,
    starts_at: '2026-12-10T16:00:00Z',
    ends_at: '2026-12-17T16:00:00Z',
    first_seen_at: '2026-12-10T16:05:00Z',
    last_seen_at: '2026-12-13T10:00:00Z',
    status: 'active',
    account_ownership: [],
    mark: null,
    ...overrides,
  };
}

export function makeScan(overrides: Partial<ScanRun> = {}): ScanRun {
  return {
    id: 1,
    connector: 'epic',
    trigger: 'scheduled',
    started_at: '2026-12-13T09:00:00Z',
    finished_at: '2026-12-13T09:00:05Z',
    status: 'ok',
    offers_found: 2,
    message: null,
    ...overrides,
  };
}

export function makePlatform(overrides: Partial<Platform> = {}): Platform {
  return {
    slug: 'epic',
    name: 'Epic Games Store',
    enabled: true,
    capabilities: ['discover_public'],
    state: 'ok',
    last_scan: makeScan(),
    last_success_at: '2026-12-13T09:00:05Z',
    active_offers: 1,
    ...overrides,
  };
}

export const PLATFORMS: Platform[] = [
  makePlatform(),
  makePlatform({
    slug: 'steam',
    name: 'Steam',
    state: 'degraded',
    last_scan: makeScan({ id: 2, connector: 'steam', status: 'degraded', message: 'HTTP 403' }),
    active_offers: 0,
  }),
  makePlatform({ slug: 'gog', name: 'GOG', state: 'unknown', last_scan: null, last_success_at: null, active_offers: 0 }),
];

export function scanList(items: ScanRun[], overrides: Partial<ScanList> = {}): ScanList {
  return { items, total: items.length, limit: 10, offset: 0, running: false, ...overrides };
}

export function makeChannel(overrides: Partial<NotificationChannel> = {}): NotificationChannel {
  return {
    id: 1,
    name: 'Salon jeux',
    enabled: true,
    webhook_hint: 'discord.com/api/webhooks/…/••••abcd',
    events: { new_offer: true, reminder_3d: false, reminder_1d: true, reminder_6h: false, weekly_summary: false },
    platforms: [],
    kinds: [],
    created_at: '2026-12-01T10:00:00Z',
    updated_at: null,
    last_sent_at: null,
    ...overrides,
  };
}

export function makeNotification(overrides: Partial<NotificationRecord> = {}): NotificationRecord {
  return {
    id: 1,
    channel_id: 1,
    channel_name: 'Salon jeux',
    type: 'new_offer',
    offer_id: 1,
    offer_title: 'Jeu Exemple',
    status: 'sent',
    attempts: 1,
    created_at: '2026-12-13T09:00:00Z',
    sent_at: '2026-12-13T09:00:02Z',
    next_attempt_at: null,
    error: null,
    ...overrides,
  };
}

export function makeNotificationSettings(overrides: Partial<NotificationSettings> = {}): NotificationSettings {
  return {
    weekly_summary_day: 0,
    weekly_summary_hour: 9,
    timezone: 'Europe/Paris',
    encryption_available: true,
    ...overrides,
  };
}

/** Fake Discord webhook URL built at runtime (random id and token, never a real webhook). */
export function makeFakeWebhookUrl(host = 'discord.com'): string {
  const id = Array.from(crypto.getRandomValues(new Uint8Array(18)), (b) => String(b % 10)).join('');
  const token = Array.from(crypto.getRandomValues(new Uint8Array(32)), (b) => (b % 36).toString(36)).join('');
  return ['https:/', host, 'api', 'webhooks', id, token].join('/');
}

/** Fictional Steam account (masked key hint only, as returned by the API). */
export function makeAccount(overrides: Partial<Account> = {}): Account {
  return {
    id: 1,
    platform: 'steam',
    label: 'Compte principal',
    steam_id: '76500000000000001',
    key_hint: '••••AB12',
    enabled: true,
    state: 'ok',
    message: null,
    last_checked_at: '2026-12-13T09:01:00Z',
    created_at: '2026-12-01T10:00:00Z',
    ...overrides,
  };
}

export function makeAccountOwnership(overrides: Partial<AccountOwnership> = {}): AccountOwnership {
  return {
    account_id: 1,
    account_label: 'Compte principal',
    status: 'unknown',
    checked_at: '2026-12-13T09:01:00Z',
    ...overrides,
  };
}

/** Fake Steam Web API key generated at runtime (32 random hex characters, never a real key). */
export function makeFakeSteamApiKey(): string {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, '0'))
    .join('')
    .toUpperCase();
}

/** Fake SteamID64 generated at runtime (17 digits). */
export function makeFakeSteamId(): string {
  return `765${Array.from(crypto.getRandomValues(new Uint8Array(14)), (b) => String(b % 10)).join('')}`;
}
