import type { ReactNode } from 'react';
import { useAuth } from './AuthContext';
import { LoginForm } from './LoginForm';
import { SetupForm } from './SetupForm';

export function AuthGate({ children }: { children: ReactNode }) {
  const { state, refresh } = useAuth();

  switch (state.kind) {
    case 'loading':
      return (
        <main className="auth-screen">
          <p role="status">Chargement…</p>
        </main>
      );
    case 'error':
      return (
        <main className="auth-screen">
          <div className="card auth-card">
            <h1>ZeroLoot</h1>
            <p role="alert" className="alert alert-error">
              {state.message}
            </p>
            <button type="button" className="button" onClick={() => void refresh()}>
              Réessayer
            </button>
          </div>
        </main>
      );
    case 'setup':
      return <SetupForm />;
    case 'login':
      return <LoginForm sessionExpired={state.sessionExpired} />;
    case 'authenticated':
      return <>{children}</>;
  }
}
