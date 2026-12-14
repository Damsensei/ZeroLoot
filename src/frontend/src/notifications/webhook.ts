/**
 * Client-side check of a Discord webhook URL, mirroring the backend rule:
 * https://discord.com/api/webhooks/<id>/<token> (or discordapp.com). The backend remains authoritative.
 */
const WEBHOOK_PATTERN = /^https:\/\/(?:discord|discordapp)\.com\/api\/webhooks\/\d+\/[A-Za-z0-9_-]+\/?$/;

export function isValidWebhookUrl(value: string): boolean {
  return WEBHOOK_PATTERN.test(value.trim());
}

export const INVALID_WEBHOOK_MESSAGE =
  'URL de webhook Discord invalide : attendu https://discord.com/api/webhooks/<id>/<jeton> (ou discordapp.com).';

export const ENCRYPTION_UNAVAILABLE_MESSAGE =
  'Chiffrement indisponible : définissez ZEROLOOT_MASTER_KEY_FILE (clé base64 de 32 octets) pour ajouter ou tester un webhook. La découverte des offres continue de fonctionner.';
