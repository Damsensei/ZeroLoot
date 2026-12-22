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
  /** Phase 4: secrets (webhooks) can be encrypted. Optional for older backends. */
  encryption_available?: boolean;
  time: string;
}

// Phase 3 — discovery (offers, platforms, scans). Dates are ISO 8601 UTC strings.

export type OfferStatus = 'upcoming' | 'active' | 'expired';
export type OfferStatusFilter = 'current' | 'active' | 'upcoming' | 'expired' | 'all';
export type OfferKind = 'game' | 'dlc';
export type OfferOwnership = 'permanent' | 'subscription';
/** D011: manual mark, set by the user; marked offers are never announced nor reminded. */
export type OfferMark = 'owned' | 'ignored';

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
  /** Phase 5: per-account ownership (empty when no account). Distinct from `ownership` (licence type). */
  account_ownership?: AccountOwnership[];
  /** D011: manual mark (`null` = none). Missing on older backends. */
  mark?: OfferMark | null;
}

export interface OfferMarkResult {
  id: number;
  mark: OfferMark | null;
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

// Phase 4 — Discord notifications. The webhook URL is write-only: the API only returns a masked hint.

export type NotificationEvent = 'new_offer' | 'reminder_3d' | 'reminder_1d' | 'reminder_6h' | 'weekly_summary';
export type NotificationEvents = Record<NotificationEvent, boolean>;
export type NotificationType = NotificationEvent | 'current_offers' | 'test';
export type NotificationStatus = 'pending' | 'sent' | 'failed';

export interface NotificationChannel {
  id: number;
  name: string;
  enabled: boolean;
  webhook_hint: string;
  events: NotificationEvents;
  /** Empty = all platforms. */
  platforms: string[];
  /** Empty = all kinds. */
  kinds: OfferKind[];
  created_at: string;
  updated_at: string | null;
  last_sent_at: string | null;
}

export interface ChannelCreate {
  name: string;
  webhook_url: string;
  enabled?: boolean;
  events?: NotificationEvents;
  platforms?: string[];
  kinds?: OfferKind[];
}

/** Partial update; `webhook_url` present = replace the stored webhook. */
export type ChannelUpdate = Partial<ChannelCreate>;

export interface NotificationQueued {
  notification_id: number;
}

export interface CurrentOffersQueued extends NotificationQueued {
  offers: number;
}

export interface NotificationRecord {
  id: number;
  channel_id: number;
  channel_name: string;
  type: NotificationType;
  offer_id: number | null;
  offer_title: string | null;
  status: NotificationStatus;
  attempts: number;
  created_at: string;
  sent_at: string | null;
  next_attempt_at: string | null;
  error: string | null;
}

export interface NotificationHistory {
  items: NotificationRecord[];
  total: number;
  page: number;
  page_size: number;
}

export interface NotificationSettings {
  /** 0 = Monday … 6 = Sunday. */
  weekly_summary_day: number;
  weekly_summary_hour: number;
  timezone: string;
  encryption_available: boolean;
}

export type NotificationSettingsUpdate = Pick<NotificationSettings, 'weekly_summary_day' | 'weekly_summary_hour'>;

// Phase 5 — platform accounts and Steam ownership. The Web API key is write-only: only a masked hint is returned.

export type AccountPlatform = 'steam';
export type AccountState = 'ok' | 'error' | 'unknown';
export type OwnershipStatus = 'owned' | 'not_owned' | 'unknown';

export interface Account {
  id: number;
  platform: AccountPlatform;
  label: string;
  steam_id: string;
  key_hint: string;
  enabled: boolean;
  state: AccountState;
  message: string | null;
  last_checked_at: string | null;
  created_at: string;
}

export interface AccountCreate {
  platform: AccountPlatform;
  label: string;
  /** SteamID64 (17 digits) or https://steamcommunity.com/profiles/<steamid64>. */
  steam_id: string;
  api_key: string;
  enabled?: boolean;
}

/** Partial update; `api_key` present = replace the stored key. */
export type AccountUpdate = Partial<Pick<AccountCreate, 'label' | 'enabled' | 'steam_id' | 'api_key'>>;

export interface AccountCheckQueued {
  status: 'queued';
}

export interface AccountSettings {
  notify_skip_owned: boolean;
}

/** Ownership of one offer for one account. */
export interface AccountOwnership {
  account_id: number;
  account_label: string;
  status: OwnershipStatus;
  checked_at: string | null;
}
