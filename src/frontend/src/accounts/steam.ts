/**
 * Client-side check of a Steam account identifier, mirroring the backend rule: a SteamID64 (17 digits)
 * or https://steamcommunity.com/profiles/<steamid64>. Vanity URLs (/id/<name>) are not resolved.
 * The backend remains authoritative.
 */
const STEAM_ID64 = /^\d{17}$/;
const PROFILE_URL = /^https:\/\/steamcommunity\.com\/profiles\/(\d{17})\/?$/;
const VANITY_URL = /^(?:https?:\/\/)?(?:www\.)?steamcommunity\.com\/id\//i;

export const STEAM_API_KEY_URL = 'https://steamcommunity.com/dev/apikey';

export const VANITY_URL_MESSAGE =
  'Les URL personnalisées ne sont pas prises en charge, utilisez l’URL /profiles/ ou le SteamID64';

export const INVALID_STEAM_ID_MESSAGE =
  'Identifiant Steam invalide : attendu un SteamID64 (17 chiffres) ou https://steamcommunity.com/profiles/<SteamID64>.';

export const ACCOUNT_ENCRYPTION_UNAVAILABLE_MESSAGE =
  'Chiffrement indisponible : définissez ZEROLOOT_MASTER_KEY_FILE (clé base64 de 32 octets) pour ajouter ou vérifier un compte. La découverte des offres continue de fonctionner.';

export type SteamIdCheck = { ok: true } | { ok: false; message: string };

export function checkSteamId(value: string): SteamIdCheck {
  const trimmed = value.trim();
  if (STEAM_ID64.test(trimmed) || PROFILE_URL.test(trimmed)) return { ok: true };
  if (VANITY_URL.test(trimmed)) return { ok: false, message: VANITY_URL_MESSAGE };
  return { ok: false, message: INVALID_STEAM_ID_MESSAGE };
}
