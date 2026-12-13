import { useState, type FormEvent } from 'react';
import { ApiError } from '../api/client';
import { useAuth } from './AuthContext';

export function LoginForm({ sessionExpired = false }: { sessionExpired?: boolean }) {
  const { login } = useAuth();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login({ username: username.trim(), password });
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setError('Identifiant ou mot de passe incorrect.');
      } else {
        setError(err instanceof ApiError ? err.message : 'Erreur inattendue.');
      }
      setSubmitting(false);
    }
  }

  return (
    <main className="auth-screen">
      <form className="card auth-card" onSubmit={handleSubmit} noValidate>
        <h1>ZeroLoot</h1>
        <p className="muted">Connectez-vous pour accéder à l’interface.</p>
        {sessionExpired && !error && (
          <p role="status" className="alert alert-info">
            Votre session a expiré. Reconnectez-vous.
          </p>
        )}
        <div className="field">
          <label htmlFor="login-username">Nom d’utilisateur</label>
          <input
            id="login-username"
            name="username"
            autoComplete="username"
            required
            value={username}
            onChange={(e) => setUsername(e.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="login-password">Mot de passe</label>
          <input
            id="login-password"
            name="password"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        {error && (
          <p role="alert" className="alert alert-error">
            {error}
          </p>
        )}
        <button type="submit" className="button button-primary" disabled={submitting || !username || !password}>
          {submitting ? 'Connexion…' : 'Se connecter'}
        </button>
      </form>
    </main>
  );
}
