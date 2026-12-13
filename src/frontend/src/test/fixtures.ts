import type { Offer, Platform, ScanList, ScanRun } from '../api/types';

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
