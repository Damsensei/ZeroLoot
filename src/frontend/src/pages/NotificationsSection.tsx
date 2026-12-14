import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../api/client';
import type { ChannelCreate, ChannelUpdate, NotificationChannel, NotificationSettings } from '../api/types';
import { Badge } from '../components/Badge';
import { errorMessage } from '../components/errors';
import { formatDateTime } from '../format/time';
import { ChannelForm, type PlatformOption } from '../notifications/ChannelForm';
import { NotificationHistory } from '../notifications/NotificationHistory';
import { WeeklySummaryForm } from '../notifications/WeeklySummaryForm';
import { ENCRYPTION_UNAVAILABLE_MESSAGE } from '../notifications/webhook';

type Feedback = { tone: 'info' | 'error'; text: string } | null;
type Editing = { mode: 'create' } | { mode: 'edit'; channel: NotificationChannel } | null;
type Confirm = { action: 'delete' | 'send-current'; channel: NotificationChannel } | null;

/** Discord notification channels, weekly summary settings and delivery history (settings page). */
export function NotificationsSection() {
  const [settings, setSettings] = useState<NotificationSettings | null>(null);
  const [channels, setChannels] = useState<NotificationChannel[] | null>(null);
  const [platforms, setPlatforms] = useState<PlatformOption[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  const [historyKey, setHistoryKey] = useState(0);
  const [feedback, setFeedback] = useState<Feedback>(null);
  const [editing, setEditing] = useState<Editing>(null);
  const [confirm, setConfirm] = useState<Confirm>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    Promise.all([
      api.getChannels(),
      api.getNotificationSettings().catch(() => null),
      api.getPlatforms().catch(() => null),
    ]).then(
      ([channelList, notificationSettings, platformList]) => {
        if (!active) return;
        setChannels(channelList);
        if (notificationSettings) setSettings(notificationSettings);
        if (platformList) setPlatforms(platformList.items.map(({ slug, name }) => ({ slug, name })));
        setLoadError(null);
      },
      (error: unknown) => {
        if (active) setLoadError(errorMessage(error));
      },
    );
    return () => {
      active = false;
    };
  }, [reload]);

  // Unknown (settings not loaded) is treated as available: the backend answers 503 if it is not.
  const encryptionAvailable = settings?.encryption_available ?? true;

  const refreshAll = useCallback(() => {
    setReload((n) => n + 1);
    setHistoryKey((n) => n + 1);
  }, []);

  async function run(action: () => Promise<string>, failure: string): Promise<boolean> {
    setBusy(true);
    setFeedback(null);
    try {
      setFeedback({ tone: 'info', text: await action() });
      return true;
    } catch (error) {
      setFeedback({ tone: 'error', text: `${failure} : ${errorMessage(error)}` });
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function handleSubmit(body: ChannelCreate | ChannelUpdate): Promise<boolean> {
    const current = editing;
    if (!current) return false;
    const ok = await run(
      async () => {
        if (current.mode === 'create') {
          const created = await api.createChannel(body as ChannelCreate);
          return `Canal « ${created.name} » ajouté.`;
        }
        const updated = await api.updateChannel(current.channel.id, body);
        return `Canal « ${updated.name} » mis à jour.`;
      },
      current.mode === 'create' ? 'Impossible d’ajouter le canal' : 'Impossible de modifier le canal',
    );
    if (ok) {
      setEditing(null);
      setReload((n) => n + 1);
    }
    return ok;
  }

  async function handleToggle(channel: NotificationChannel) {
    const ok = await run(async () => {
      const updated = await api.updateChannel(channel.id, { enabled: !channel.enabled });
      return `Canal « ${updated.name} » ${updated.enabled ? 'activé' : 'désactivé'}.`;
    }, 'Impossible de modifier le canal');
    if (ok) setReload((n) => n + 1);
  }

  async function handleTest(channel: NotificationChannel) {
    const ok = await run(async () => {
      await api.testChannel(channel.id);
      return `Message de test mis en file d’envoi pour « ${channel.name} ».`;
    }, 'Impossible d’envoyer le message de test');
    if (ok) setHistoryKey((n) => n + 1);
  }

  async function handleConfirm() {
    if (!confirm) return;
    const { action, channel } = confirm;
    setConfirm(null);
    if (action === 'delete') {
      const ok = await run(async () => {
        await api.deleteChannel(channel.id);
        return `Canal « ${channel.name} » supprimé.`;
      }, 'Impossible de supprimer le canal');
      if (ok) {
        if (editing?.mode === 'edit' && editing.channel.id === channel.id) setEditing(null);
        refreshAll();
      }
    } else {
      const ok = await run(async () => {
        const queued = await api.sendCurrentOffers(channel.id);
        const offers = queued.offers === 1 ? '1 offre' : `${queued.offers} offres`;
        return `Récapitulatif des offres en cours (${offers}) mis en file d’envoi pour « ${channel.name} ».`;
      }, 'Impossible d’envoyer les offres en cours');
      if (ok) setHistoryKey((n) => n + 1);
    }
  }

  return (
    <div className="card" aria-labelledby="notifications-title">
      <div className="card-header">
        <h2 id="notifications-title">Notifications Discord</h2>
        <button
          type="button"
          className="button button-primary"
          disabled={!encryptionAvailable || editing?.mode === 'create'}
          onClick={() => {
            setFeedback(null);
            setEditing({ mode: 'create' });
          }}
        >
          Ajouter un canal
        </button>
      </div>

      {!encryptionAvailable && (
        <p role="alert" className="alert alert-warning">
          {ENCRYPTION_UNAVAILABLE_MESSAGE}
        </p>
      )}
      {feedback && (
        <p role={feedback.tone === 'error' ? 'alert' : 'status'} className={`alert alert-${feedback.tone}`}>
          {feedback.text}
        </p>
      )}

      {confirm && (
        <ConfirmPanel
          message={
            confirm.action === 'delete'
              ? `Supprimer définitivement le canal « ${confirm.channel.name} » ? Son historique d’envoi sera aussi supprimé.`
              : `Envoyer sur « ${confirm.channel.name} » un seul message récapitulatif des offres actuellement en cours ?`
          }
          confirmLabel={confirm.action === 'delete' ? 'Confirmer la suppression' : 'Confirmer l’envoi'}
          danger={confirm.action === 'delete'}
          onConfirm={() => void handleConfirm()}
          onCancel={() => setConfirm(null)}
        />
      )}

      {loadError && (
        <div>
          <p role="alert" className="alert alert-error">
            Impossible de charger les canaux de notification : {loadError}
          </p>
          <button type="button" className="button" onClick={() => setReload((n) => n + 1)}>
            Recharger les canaux
          </button>
        </div>
      )}
      {!channels && !loadError && <p className="muted">Chargement des canaux de notification…</p>}
      {channels &&
        (channels.length === 0 ? (
          <p className="muted">Aucun canal configuré. Ajoutez un webhook Discord pour recevoir les offres.</p>
        ) : (
          <ul className="channel-list" aria-label="Canaux de notification">
            {channels.map((channel) => (
              <li key={channel.id} className="channel-item" aria-label={channel.name}>
                <div className="channel-main">
                  <strong>{channel.name}</strong>{' '}
                  <Badge tone={channel.enabled ? 'success' : 'neutral'}>
                    {channel.enabled ? 'Activé' : 'Désactivé'}
                  </Badge>
                  <div className="muted small">
                    Webhook : <code>{channel.webhook_hint}</code> · Dernier envoi :{' '}
                    {formatDateTime(channel.last_sent_at, 'jamais')}
                  </div>
                </div>
                <div className="actions">
                  <label className="radio">
                    <input
                      type="checkbox"
                      checked={channel.enabled}
                      disabled={busy}
                      onChange={() => void handleToggle(channel)}
                      aria-label={`Activer le canal ${channel.name}`}
                    />
                    Activé
                  </label>
                  <button
                    type="button"
                    className="button"
                    disabled={busy || !encryptionAvailable}
                    onClick={() => void handleTest(channel)}
                    aria-label={`Tester le canal ${channel.name}`}
                  >
                    Tester
                  </button>
                  <button
                    type="button"
                    className="button"
                    disabled={busy || !encryptionAvailable}
                    onClick={() => setConfirm({ action: 'send-current', channel })}
                    aria-label={`Envoyer les offres en cours sur ${channel.name}`}
                  >
                    Envoyer les offres en cours
                  </button>
                  <button
                    type="button"
                    className="button"
                    disabled={busy}
                    onClick={() => {
                      setFeedback(null);
                      setEditing({ mode: 'edit', channel });
                    }}
                    aria-label={`Modifier le canal ${channel.name}`}
                  >
                    Modifier
                  </button>
                  <button
                    type="button"
                    className="button button-danger"
                    disabled={busy}
                    onClick={() => setConfirm({ action: 'delete', channel })}
                    aria-label={`Supprimer le canal ${channel.name}`}
                  >
                    Supprimer
                  </button>
                </div>
              </li>
            ))}
          </ul>
        ))}

      {editing && (
        <ChannelForm
          key={editing.mode === 'edit' ? editing.channel.id : 'new'}
          channel={editing.mode === 'edit' ? editing.channel : undefined}
          platforms={platforms}
          encryptionAvailable={encryptionAvailable}
          onSubmit={handleSubmit}
          onCancel={() => setEditing(null)}
        />
      )}

      {settings && (
        <WeeklySummaryForm settings={settings} onSaved={(saved) => setSettings({ ...settings, ...saved })} />
      )}

      <NotificationHistory refreshKey={historyKey} />
    </div>
  );
}

interface ConfirmPanelProps {
  message: string;
  confirmLabel: string;
  danger: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

/** Inline confirmation; focus goes to the safe choice (cancel). */
function ConfirmPanel({ message, confirmLabel, danger, onConfirm, onCancel }: ConfirmPanelProps) {
  const cancelRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    cancelRef.current?.focus();
  }, [message]);

  return (
    <div role="alertdialog" aria-label="Confirmation" aria-describedby="notif-confirm-message" className="confirm">
      <p id="notif-confirm-message">{message}</p>
      <div className="actions">
        <button type="button" className={`button ${danger ? 'button-danger' : 'button-primary'}`} onClick={onConfirm}>
          {confirmLabel}
        </button>
        <button ref={cancelRef} type="button" className="button" onClick={onCancel}>
          Annuler
        </button>
      </div>
    </div>
  );
}
