import { type FormEvent, useEffect, useId, useRef, useState } from 'react';
import type {
  ChannelCreate,
  ChannelUpdate,
  NotificationChannel,
  NotificationEvent,
  NotificationEvents,
  OfferKind,
} from '../api/types';
import { KIND_LABELS, NOTIFICATION_EVENT_LABELS } from '../components/labels';
import { INVALID_WEBHOOK_MESSAGE, isValidWebhookUrl } from './webhook';

export interface PlatformOption {
  slug: string;
  name: string;
}

interface ChannelFormProps {
  /** Channel being edited; undefined = creation. */
  channel?: NotificationChannel;
  platforms: PlatformOption[];
  /** False when the master key is missing: the webhook URL cannot be stored. */
  encryptionAvailable: boolean;
  /** Resolves true on success. The form never keeps the webhook URL after a submission. */
  onSubmit: (body: ChannelCreate | ChannelUpdate) => Promise<boolean>;
  onCancel: () => void;
}

const EVENT_KEYS = Object.keys(NOTIFICATION_EVENT_LABELS) as NotificationEvent[];
const KIND_KEYS = Object.keys(KIND_LABELS) as OfferKind[];

const DEFAULT_EVENTS: NotificationEvents = {
  new_offer: true,
  reminder_3d: false,
  reminder_1d: true,
  reminder_6h: false,
  weekly_summary: false,
};

function toggle<T>(list: T[], value: T, checked: boolean): T[] {
  return checked ? (list.includes(value) ? list : [...list, value]) : list.filter((item) => item !== value);
}

/** Add / edit form for a Discord channel. The webhook URL is write-only. */
export function ChannelForm({ channel, platforms, encryptionAvailable, onSubmit, onCancel }: ChannelFormProps) {
  const editing = channel !== undefined;
  const ids = useId();
  const nameRef = useRef<HTMLInputElement>(null);
  const [name, setName] = useState(channel?.name ?? '');
  const [url, setUrl] = useState('');
  const [enabled, setEnabled] = useState(channel?.enabled ?? true);
  const [events, setEvents] = useState<NotificationEvents>(channel?.events ?? DEFAULT_EVENTS);
  const [selectedPlatforms, setSelectedPlatforms] = useState<string[]>(channel?.platforms ?? []);
  const [kinds, setKinds] = useState<OfferKind[]>(channel?.kinds ?? []);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    nameRef.current?.focus();
  }, []);

  // Platforms referenced by the channel but unknown to the server list are kept visible.
  const platformOptions: PlatformOption[] = [
    ...platforms,
    ...selectedPlatforms.filter((slug) => !platforms.some((p) => p.slug === slug)).map((slug) => ({ slug, name: slug })),
  ];

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedName = name.trim();
    const trimmedUrl = url.trim();
    if (!trimmedName) {
      setError('Le nom du canal est obligatoire.');
      return;
    }
    if (!editing && !trimmedUrl) {
      setError('L’URL du webhook Discord est obligatoire.');
      return;
    }
    if (trimmedUrl && !isValidWebhookUrl(trimmedUrl)) {
      setError(INVALID_WEBHOOK_MESSAGE);
      return;
    }
    if (trimmedUrl && !encryptionAvailable) {
      setError('Chiffrement indisponible : impossible d’enregistrer une URL de webhook.');
      return;
    }

    const body: ChannelUpdate = { name: trimmedName, enabled, events, platforms: selectedPlatforms, kinds };
    if (trimmedUrl) body.webhook_url = trimmedUrl;

    setError(null);
    setSubmitting(true);
    // The URL leaves the component state as soon as it is sent, whatever the outcome.
    setUrl('');
    const ok = await onSubmit(body as ChannelCreate);
    setSubmitting(false);
    if (!ok) nameRef.current?.focus();
  }

  const title = editing ? `Modifier le canal « ${channel.name} »` : 'Ajouter un canal Discord';
  const urlHelpId = `${ids}-url-help`;

  return (
    <form className="channel-form" aria-label={title} noValidate onSubmit={(e) => void handleSubmit(e)}>
      <h3>{title}</h3>
      {error && (
        <p role="alert" className="alert alert-error">
          {error}
        </p>
      )}
      <div className="field">
        <label htmlFor={`${ids}-name`}>Nom du canal</label>
        <input
          ref={nameRef}
          id={`${ids}-name`}
          type="text"
          maxLength={100}
          required
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
      </div>
      <div className="field">
        <label htmlFor={`${ids}-url`}>URL du webhook Discord</label>
        <input
          id={`${ids}-url`}
          type="url"
          name="webhook_url"
          autoComplete="off"
          spellCheck={false}
          required={!editing}
          disabled={!encryptionAvailable}
          aria-describedby={urlHelpId}
          placeholder={
            editing ? 'Laisser vide pour conserver l’URL actuelle' : 'https://discord.com/api/webhooks/…'
          }
          value={url}
          onChange={(e) => setUrl(e.target.value)}
        />
        <p id={urlHelpId} className="muted small">
          {editing && <>Webhook actuel : {channel.webhook_hint}. </>}
          L’URL est chiffrée sur le serveur et n’est jamais réaffichée.
        </p>
      </div>
      <label className="radio">
        <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
        Canal activé
      </label>

      <fieldset className="fieldset">
        <legend>Événements notifiés</legend>
        {EVENT_KEYS.map((key) => (
          <label key={key} className="radio">
            <input
              type="checkbox"
              checked={events[key]}
              onChange={(e) => setEvents({ ...events, [key]: e.target.checked })}
            />
            {NOTIFICATION_EVENT_LABELS[key]}
          </label>
        ))}
        {!editing && (
          <p className="muted small">
            Les offres déjà connues au moment de l’ajout ne sont pas envoyées. Utilisez « Envoyer les offres en
            cours » pour recevoir un récapitulatif.
          </p>
        )}
      </fieldset>

      <fieldset className="fieldset">
        <legend>Plateformes (aucune cochée = toutes)</legend>
        {platformOptions.length === 0 && <p className="muted small">Liste des plateformes indisponible.</p>}
        {platformOptions.map((platform) => (
          <label key={platform.slug} className="radio">
            <input
              type="checkbox"
              checked={selectedPlatforms.includes(platform.slug)}
              onChange={(e) => setSelectedPlatforms(toggle(selectedPlatforms, platform.slug, e.target.checked))}
            />
            {platform.name}
          </label>
        ))}
      </fieldset>

      <fieldset className="fieldset">
        <legend>Types (aucun coché = tous)</legend>
        {KIND_KEYS.map((kind) => (
          <label key={kind} className="radio">
            <input
              type="checkbox"
              checked={kinds.includes(kind)}
              onChange={(e) => setKinds(toggle(kinds, kind, e.target.checked))}
            />
            {KIND_LABELS[kind]}
          </label>
        ))}
      </fieldset>

      <div className="actions">
        <button type="submit" className="button button-primary" disabled={submitting}>
          {editing ? 'Enregistrer les modifications' : 'Ajouter le canal'}
        </button>
        <button type="button" className="button" onClick={onCancel}>
          Annuler
        </button>
      </div>
    </form>
  );
}
