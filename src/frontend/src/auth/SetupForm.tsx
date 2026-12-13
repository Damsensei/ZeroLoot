import { useState, type FormEvent } from 'react';
import { ApiError } from '../api/client';
import { useAuth } from './AuthContext';
import { MIN_PASSWORD_LENGTH, validateSetup } from './validation';

export function SetupForm() {
  const { setup, refresh } = useAuth();
  const [username, setUsername] = useState('admin');
  const [password, setPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const validationError = validateSetup(username, password, confirmation);
    setError(validationError);
    if (validationError) return;

    setSubmitting(true);
    try {
      await setup({ username: username.trim(), password });
    } catch (err) {
      setSubmitting(false);
      if (err instanceof ApiError && err.status === 409) {
        // Another session already created the admin account: go to login.
        await refresh();
        return;
      }
      setError(err instanceof ApiError ? err.message : 'Erreur inattendue.');
    }
  }

  return (
    <main className="auth-screen">
      <form className="card auth-card" onSubmit={handleSubmit} noValidate>
        <h1>Bienvenue dans ZeroLoot</h1>
        <p className="muted">
          Premier lancement : créez le compte administrateur local. Le mot de passe doit contenir au moins{' '}
          {MIN_PASSWORD_LENGTH} caractères.
        </p>
        <div className="field">
          <label htmlFor="setup-username">Nom d’utilisateur</label>
          <input
            id="setup-username"
            name="username"
            autoComplete="username"
            required
            value={username}
            onChange={(e) => setUsername(e.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="setup-password">Mot de passe</label>
          <input
            id="setup-password"
            name="password"
            type="password"
            autoComplete="new-password"
            minLength={MIN_PASSWORD_LENGTH}
            required
            aria-describedby="setup-password-hint"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          <small id="setup-password-hint" className="muted">
            {MIN_PASSWORD_LENGTH} caractères minimum.
          </small>
        </div>
        <div className="field">
          <label htmlFor="setup-confirmation">Confirmation du mot de passe</label>
          <input
            id="setup-confirmation"
            name="confirmation"
            type="password"
            autoComplete="new-password"
            required
            value={confirmation}
            onChange={(e) => setConfirmation(e.target.value)}
          />
        </div>
        {error && (
          <p role="alert" className="alert alert-error">
            {error}
          </p>
        )}
        <button type="submit" className="button button-primary" disabled={submitting}>
          {submitting ? 'Création…' : 'Créer le compte administrateur'}
        </button>
      </form>
    </main>
  );
}
