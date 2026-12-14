import { useEffect, useId, useRef, useState, type FormEvent } from 'react';
import { api } from '../api/client';
import type { Account, AccountSettings } from '../api/types';
import {
  ACCOUNT_ENCRYPTION_UNAVAILABLE_MESSAGE,
  STEAM_API_KEY_URL,
  checkSteamId,
} from '../accounts/steam';
import { Badge } from '../components/Badge';
import { ConfirmPanel } from '../components/ConfirmPanel';
import { errorMessage } from '../components/errors';
import { ACCOUNT_STATE_LABELS, toneOf } from '../components/labels';
import { formatDateTime } from '../format/time';

type Feedback = { tone: 'info' | 'error'; text: string } | null;

/** Steam platform accounts (ownership check through the official Web API) and the related setting. */
export function AccountsSection() {
  const [accounts, setAccounts] = useState<Account[] | null>(null);
  const [settings, setSettings] = useState<AccountSettings | null>(null);
  const [encryptionAvailable, setEncryptionAvailable] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  const [feedback, setFeedback] = useState<Feedback>(null);
  const [confirm, setConfirm] = useState<Account | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    Promise.all([
      api.getAccounts(),
      api.getAccountSettings().catch(() => null),
      api.systemInfo().catch(() => null),
    ]).then(
      ([list, accountSettings, info]) => {
        if (!active) return;
        setAccounts(list);
        if (accountSettings) setSettings(accountSettings);
        // Unknown is treated as available: the backend answers 503 if it is not.
        setEncryptionAvailable(info?.encryption_available ?? true);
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

  const refresh = () => setReload((n) => n + 1);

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

  async function handleToggle(account: Account) {
    const ok = await run(async () => {
      const updated = await api.updateAccount(account.id, { enabled: !account.enabled });
      return `Compte « ${updated.label} » ${updated.enabled ? 'activé' : 'désactivé'}.`;
    }, 'Impossible de modifier le compte');
    if (ok) refresh();
  }

  async function handleCheck(account: Account) {
    const ok = await run(async () => {
      await api.checkAccount(account.id);
      return `Vérification lancée pour « ${account.label} ».`;
    }, 'Impossible de lancer la vérification');
    if (ok) refresh();
  }

  async function handleDelete() {
    if (!confirm) return;
    const account = confirm;
    setConfirm(null);
    const ok = await run(async () => {
      await api.deleteAccount(account.id);
      return `Compte « ${account.label} » supprimé.`;
    }, 'Impossible de supprimer le compte');
    if (ok) refresh();
  }

  async function handleSkipOwned(value: boolean) {
    await run(async () => {
      const saved = await api.updateAccountSettings({ notify_skip_owned: value });
      setSettings(saved);
      return 'Réglage des notifications enregistré.';
    }, 'Impossible d’enregistrer le réglage');
  }

  return (
    <div className="card" aria-labelledby="accounts-title">
      <h2 id="accounts-title">Comptes</h2>
      <p className="muted">
        Comptes Steam utilisés pour vérifier, via l’API Web officielle, si une offre est déjà dans votre bibliothèque.
        La possession des DLC n’est pas vérifiable par cette API : elle est affichée « Inconnu ».
      </p>

      {!encryptionAvailable && (
        <p role="alert" className="alert alert-warning">
          {ACCOUNT_ENCRYPTION_UNAVAILABLE_MESSAGE}
        </p>
      )}
      {feedback && (
        <p role={feedback.tone === 'error' ? 'alert' : 'status'} className={`alert alert-${feedback.tone}`}>
          {feedback.text}
        </p>
      )}

      {confirm && (
        <ConfirmPanel
          message={`Supprimer définitivement le compte « ${confirm.label} » ? Sa clé et ses résultats de possession seront aussi supprimés.`}
          confirmLabel="Confirmer la suppression"
          danger
          onConfirm={() => void handleDelete()}
          onCancel={() => setConfirm(null)}
        />
      )}

      {loadError && (
        <div>
          <p role="alert" className="alert alert-error">
            Impossible de charger les comptes : {loadError}
          </p>
          <button type="button" className="button" onClick={refresh}>
            Recharger les comptes
          </button>
        </div>
      )}
      {!accounts && !loadError && <p className="muted">Chargement des comptes…</p>}
      {accounts &&
        (accounts.length === 0 ? (
          <p className="muted">Aucun compte configuré.</p>
        ) : (
          <ul className="channel-list" aria-label="Comptes de plateforme">
            {accounts.map((account) => (
              <li key={account.id} className="channel-item" aria-label={account.label}>
                <div className="channel-main">
                  <strong>{account.label}</strong>{' '}
                  <Badge tone={toneOf(account.state)}>{ACCOUNT_STATE_LABELS[account.state]}</Badge>{' '}
                  {!account.enabled && <Badge tone="neutral">Désactivé</Badge>}
                  <div className="muted small">
                    SteamID : <code>{account.steam_id}</code> · Clé : <code>{account.key_hint}</code> · Dernier
                    contrôle : {formatDateTime(account.last_checked_at, 'jamais')}
                  </div>
                  {account.message && <div className="small">{account.message}</div>}
                </div>
                <div className="actions">
                  <label className="radio">
                    <input
                      type="checkbox"
                      checked={account.enabled}
                      disabled={busy}
                      onChange={() => void handleToggle(account)}
                      aria-label={`Activer le compte ${account.label}`}
                    />
                    Activé
                  </label>
                  <button
                    type="button"
                    className="button"
                    disabled={busy || !account.enabled || !encryptionAvailable}
                    onClick={() => void handleCheck(account)}
                    aria-label={`Vérifier le compte ${account.label}`}
                  >
                    Vérifier
                  </button>
                  <button
                    type="button"
                    className="button button-danger"
                    disabled={busy}
                    onClick={() => setConfirm(account)}
                    aria-label={`Supprimer le compte ${account.label}`}
                  >
                    Supprimer
                  </button>
                </div>
              </li>
            ))}
          </ul>
        ))}

      <SteamAccountForm
        encryptionAvailable={encryptionAvailable}
        onCreated={(account) => {
          setFeedback({ tone: 'info', text: `Compte « ${account.label} » ajouté.` });
          refresh();
        }}
      />

      {settings && (
        <label className="radio">
          <input
            type="checkbox"
            checked={settings.notify_skip_owned}
            disabled={busy}
            onChange={(e) => void handleSkipOwned(e.target.checked)}
          />
          Ne pas notifier les offres déjà possédées par tous les comptes concernés
        </label>
      )}
    </div>
  );
}

interface SteamAccountFormProps {
  encryptionAvailable: boolean;
  onCreated: (account: Account) => void;
}

/**
 * Add a Steam account. The Web API key input is uncontrolled: the key is never kept in React state,
 * it is read once on submit and the field is emptied right after the request, whatever its outcome.
 */
function SteamAccountForm({ encryptionAvailable, onCreated }: SteamAccountFormProps) {
  const ids = useId();
  const [label, setLabel] = useState('');
  const [steamId, setSteamId] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const keyRef = useRef<HTMLInputElement>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    const keyInput = keyRef.current;
    if (!label.trim()) {
      setError('Le libellé est obligatoire.');
      return;
    }
    const check = checkSteamId(steamId);
    if (!check.ok) {
      setError(check.message);
      return;
    }
    if (!keyInput?.value.trim()) {
      setError('La clé Web API Steam est obligatoire.');
      return;
    }
    setSubmitting(true);
    try {
      const created = await api.createAccount({
        platform: 'steam',
        label: label.trim(),
        steam_id: steamId.trim(),
        api_key: keyInput.value.trim(),
        enabled: true,
      });
      setLabel('');
      setSteamId('');
      onCreated(created);
    } catch (err) {
      setError(`Impossible d’ajouter le compte : ${errorMessage(err)}`);
    } finally {
      keyInput.value = '';
      setSubmitting(false);
    }
  }

  return (
    <form className="channel-form" aria-label="Ajouter un compte Steam" noValidate onSubmit={(e) => void handleSubmit(e)}>
      <h3>Ajouter un compte Steam</h3>
      {error && (
        <p role="alert" className="alert alert-error">
          {error}
        </p>
      )}
      <fieldset className="fieldset" disabled={!encryptionAvailable || submitting}>
        <div className="field">
          <label htmlFor={`${ids}-label`}>Libellé</label>
          <input id={`${ids}-label`} value={label} maxLength={100} onChange={(e) => setLabel(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor={`${ids}-steamid`}>SteamID64 ou URL de profil</label>
          <input
            id={`${ids}-steamid`}
            value={steamId}
            inputMode="url"
            autoComplete="off"
            spellCheck={false}
            placeholder="76561198000000000 ou https://steamcommunity.com/profiles/…"
            aria-describedby={`${ids}-steamid-help`}
            onChange={(e) => setSteamId(e.target.value)}
          />
          <p id={`${ids}-steamid-help`} className="muted small">
            Les URL personnalisées (/id/…) ne sont pas prises en charge.
          </p>
        </div>
        <div className="field">
          <label htmlFor={`${ids}-key`}>Clé Web API Steam</label>
          <input
            id={`${ids}-key`}
            ref={keyRef}
            type="password"
            autoComplete="off"
            spellCheck={false}
            aria-describedby={`${ids}-key-help`}
          />
          <p id={`${ids}-key-help`} className="muted small">
            Obtenez-la sur{' '}
            <a href={STEAM_API_KEY_URL} target="_blank" rel="noopener noreferrer">
              steamcommunity.com/dev/apikey
            </a>
            . Gardez-la secrète : elle donne accès à votre compte Steam en lecture.
          </p>
        </div>
        <div className="actions">
          <button type="submit" className="button button-primary">
            Ajouter le compte
          </button>
        </div>
      </fieldset>
    </form>
  );
}
