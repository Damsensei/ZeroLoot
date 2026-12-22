import type {
  Account,
  AccountCheckQueued,
  AccountCreate,
  AccountSettings,
  AccountUpdate,
  AuthStatus,
  AuthUser,
  ChannelCreate,
  ChannelUpdate,
  Credentials,
  CurrentOffersQueued,
  NotificationChannel,
  NotificationHistory,
  NotificationQueued,
  NotificationSettings,
  NotificationSettingsUpdate,
  OfferFilters,
  OfferList,
  OfferMark,
  OfferMarkResult,
  PlatformList,
  ScanList,
  ScanStarted,
  SystemInfo,
} from './types';

const NOTIFICATIONS = '/api/v1/notifications';
const ACCOUNTS = '/api/v1/accounts';

/** Error raised for any non-2xx response or network failure (status 0). */
export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

type UnauthorizedHandler = () => void;

let unauthorizedHandler: UnauthorizedHandler | null = null;

/**
 * Registers the callback invoked when an authenticated call returns 401
 * (session expired or missing). Returns an unsubscribe function.
 */
export function setUnauthorizedHandler(handler: UnauthorizedHandler | null): () => void {
  unauthorizedHandler = handler;
  return () => {
    if (unauthorizedHandler === handler) unauthorizedHandler = null;
  };
}

type HttpMethod = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';

/** Methods that change server state: they always carry a JSON body (backend CSRF hardening). */
const MUTATING_METHODS: ReadonlySet<HttpMethod> = new Set(['POST', 'PUT', 'PATCH', 'DELETE']);

interface RequestOptions {
  method?: HttpMethod;
  body?: unknown;
  /** When false, a 401 does not trigger the global unauthorized handler. */
  notifyUnauthorized?: boolean;
}

const DEFAULT_MESSAGES: Record<number, string> = {
  401: 'Authentification requise.',
  403: 'Accès refusé.',
  404: 'Ressource introuvable.',
  409: 'Conflit avec l’état actuel du serveur.',
  422: 'Données invalides.',
  429: 'Trop de requêtes, réessayez plus tard.',
};

function messageFromBody(body: unknown): string | null {
  if (body && typeof body === 'object' && 'detail' in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === 'string' && detail.trim()) return detail;
    if (Array.isArray(detail)) {
      const parts = detail
        .map((item: unknown) =>
          item && typeof item === 'object' && 'msg' in item ? String((item as { msg: unknown }).msg) : null,
        )
        .filter((msg): msg is string => Boolean(msg));
      if (parts.length) return parts.join(' ');
    }
  }
  return null;
}

async function readJson(response: Response): Promise<unknown> {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return null;
  }
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, notifyUnauthorized = true } = options;
  const headers: Record<string, string> = { Accept: 'application/json' };
  const init: RequestInit = { method, credentials: 'same-origin', headers };
  // Le backend exige Content-Type: application/json sur les requêtes mutantes
  // (sinon 415) : on envoie toujours un corps JSON, `{}` à défaut.
  if (MUTATING_METHODS.has(method)) {
    headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(body ?? {});
  } else if (body !== undefined) {
    throw new Error(`A ${method} request cannot carry a body.`);
  }

  let response: Response;
  try {
    response = await fetch(path, init);
  } catch {
    throw new ApiError(0, 'Serveur injoignable. Vérifiez que ZeroLoot est démarré.');
  }

  if (response.status === 204) return undefined as T;

  const data = await readJson(response);
  if (!response.ok) {
    if (response.status === 401 && notifyUnauthorized) unauthorizedHandler?.();
    const message =
      messageFromBody(data) ?? DEFAULT_MESSAGES[response.status] ?? `Erreur serveur (HTTP ${response.status}).`;
    throw new ApiError(response.status, message);
  }
  return data as T;
}

export const api = {
  authStatus: () => request<AuthStatus>('/api/v1/auth/status', { notifyUnauthorized: false }),
  setup: (credentials: Credentials) =>
    request<AuthUser>('/api/v1/auth/setup', { method: 'POST', body: credentials, notifyUnauthorized: false }),
  login: (credentials: Credentials) =>
    request<AuthUser>('/api/v1/auth/login', { method: 'POST', body: credentials, notifyUnauthorized: false }),
  logout: () => request<void>('/api/v1/auth/logout', { method: 'POST', body: {}, notifyUnauthorized: false }),
  systemInfo: () => request<SystemInfo>('/api/v1/system/info'),
  getOffers: (filters: OfferFilters = {}) => request<OfferList>(`/api/v1/offers?${offersQuery(filters)}`),
  setOfferMark: (id: number, mark: OfferMark | null) =>
    request<OfferMarkResult>(`/api/v1/offers/${id}/mark`, { method: 'PUT', body: { mark } }),
  getPlatforms: () => request<PlatformList>('/api/v1/platforms'),
  getScans: (limit = 20, offset = 0) =>
    request<ScanList>(`/api/v1/scans?${new URLSearchParams({ limit: String(limit), offset: String(offset) })}`),
  startScan: () => request<ScanStarted>('/api/v1/scans', { method: 'POST', body: {} }),
  getChannels: () => request<NotificationChannel[]>(`${NOTIFICATIONS}/channels`),
  createChannel: (body: ChannelCreate) =>
    request<NotificationChannel>(`${NOTIFICATIONS}/channels`, { method: 'POST', body }),
  updateChannel: (id: number, body: ChannelUpdate) =>
    request<NotificationChannel>(`${NOTIFICATIONS}/channels/${id}`, { method: 'PUT', body }),
  deleteChannel: (id: number) => request<void>(`${NOTIFICATIONS}/channels/${id}`, { method: 'DELETE', body: {} }),
  testChannel: (id: number) =>
    request<NotificationQueued>(`${NOTIFICATIONS}/channels/${id}/test`, { method: 'POST', body: {} }),
  sendCurrentOffers: (id: number) =>
    request<CurrentOffersQueued>(`${NOTIFICATIONS}/channels/${id}/send-current`, { method: 'POST', body: {} }),
  getNotificationHistory: (page = 1, pageSize = 20, channelId?: number) => {
    const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
    if (channelId !== undefined) params.set('channel_id', String(channelId));
    return request<NotificationHistory>(`${NOTIFICATIONS}/history?${params}`);
  },
  getNotificationSettings: () => request<NotificationSettings>(`${NOTIFICATIONS}/settings`),
  updateNotificationSettings: (body: NotificationSettingsUpdate) =>
    request<NotificationSettings>(`${NOTIFICATIONS}/settings`, { method: 'PUT', body }),
  getAccounts: () => request<Account[]>(ACCOUNTS),
  createAccount: (body: AccountCreate) => request<Account>(ACCOUNTS, { method: 'POST', body }),
  updateAccount: (id: number, body: AccountUpdate) => request<Account>(`${ACCOUNTS}/${id}`, { method: 'PATCH', body }),
  deleteAccount: (id: number) => request<void>(`${ACCOUNTS}/${id}`, { method: 'DELETE', body: {} }),
  checkAccount: (id: number) => request<AccountCheckQueued>(`${ACCOUNTS}/${id}/check`, { method: 'POST', body: {} }),
  getAccountSettings: () => request<AccountSettings>(`${ACCOUNTS}/settings`),
  updateAccountSettings: (body: AccountSettings) =>
    request<AccountSettings>(`${ACCOUNTS}/settings`, { method: 'PUT', body }),
};

/** Builds the offers query string; empty filters are omitted, results always sorted by end date. */
export function offersQuery(filters: OfferFilters): string {
  const params = new URLSearchParams();
  if (filters.status) params.set('status', filters.status);
  if (filters.platform) params.set('platform', filters.platform);
  if (filters.kind) params.set('kind', filters.kind);
  const q = filters.q?.trim();
  if (q) params.set('q', q);
  params.set('sort', 'ends_at');
  return params.toString();
}
