export interface AuthStatus {
  setup_required: boolean;
  authenticated: boolean;
  username: string | null;
}

export interface Credentials {
  username: string;
  password: string;
}

export interface AuthUser {
  username: string;
}

export interface DatabaseInfo {
  engine: 'sqlite';
  journal_mode: string;
  revision: string | null;
}

export interface SystemInfo {
  name: string;
  version: string;
  python_version: string;
  database: DatabaseInfo;
  data_dir: string;
  data_dir_writable: boolean;
  master_key_configured: boolean;
  time: string;
}

// Phase 3 — discovery (offers, platforms, scans). Dates are ISO 8601 UTC strings.

export type OfferStatus = 'upcoming' | 'active' | 'expired';
export type OfferStatusFilter = 'current' | 'active' | 'upcoming' | 'expired' | 'all';
export type OfferKind = 'game' | 'dlc';
export type OfferOwnership = 'permanent' | 'subscription';

export interface Offer {
  id: number;
  platform: string;
  platform_name: string;
  external_id: string;
  title: string;
  kind: OfferKind;
  ownership: OfferOwnership;
  license_platform: string;
  url: string;
  image_url: string | null;
  starts_at: string | null;
  ends_at: string | null;
  first_seen_at: string;
  last_seen_at: string;
  status: OfferStatus;
}

export interface OfferList {
  items: Offer[];
  total: number;
}

export interface OfferFilters {
  status?: OfferStatusFilter;
  platform?: string;
  kind?: OfferKind;
  q?: string;
}

export type ConnectorState = 'ok' | 'degraded' | 'error' | 'unknown';
export type ScanStatus = 'running' | 'ok' | 'degraded' | 'error';
export type ScanTrigger = 'scheduled' | 'manual' | 'startup';

export interface ScanRun {
  id: number;
  connector: string;
  trigger: ScanTrigger;
  started_at: string;
  finished_at: string | null;
  status: ScanStatus;
  offers_found: number;
  message: string | null;
}

export interface Platform {
  slug: string;
  name: string;
  enabled: boolean;
  capabilities: string[];
  state: ConnectorState;
  last_scan: ScanRun | null;
  last_success_at: string | null;
  active_offers: number;
}

export interface PlatformList {
  items: Platform[];
}

export interface ScanList {
  items: ScanRun[];
  total: number;
  limit: number;
  offset: number;
  running: boolean;
}

export interface ScanStarted {
  status: 'started';
}
