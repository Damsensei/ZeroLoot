import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react';
import { ApiError, api, setUnauthorizedHandler } from '../api/client';
import type { AuthStatus, Credentials } from '../api/types';
import { AuthContext, type AuthContextValue, type AuthState } from './AuthContext';

function stateFromStatus(status: AuthStatus): AuthState {
  if (status.setup_required) return { kind: 'setup' };
  if (status.authenticated && status.username) return { kind: 'authenticated', username: status.username };
  return { kind: 'login' };
}

async function fetchState(): Promise<AuthState> {
  try {
    return stateFromStatus(await api.authStatus());
  } catch (error) {
    const message = error instanceof ApiError ? error.message : 'Erreur inattendue.';
    return { kind: 'error', message };
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({ kind: 'loading' });

  useEffect(() => {
    let active = true;
    void fetchState().then((next) => {
      if (active) setState(next);
    });
    return () => {
      active = false;
    };
  }, []);

  // Any 401 on an authenticated call sends the user back to the login screen.
  useEffect(
    () => setUnauthorizedHandler(() => setState({ kind: 'login', sessionExpired: true })),
    [],
  );

  const refresh = useCallback(async () => {
    setState({ kind: 'loading' });
    setState(await fetchState());
  }, []);

  const login = useCallback(async (credentials: Credentials) => {
    const user = await api.login(credentials);
    setState({ kind: 'authenticated', username: user.username });
  }, []);

  const setup = useCallback(async (credentials: Credentials) => {
    const user = await api.setup(credentials);
    setState({ kind: 'authenticated', username: user.username });
  }, []);

  // Un 401 signifie que la session est déjà close : on rejoint l'écran de connexion.
  // Toute autre erreur est propagée et l'utilisateur reste connecté, car la session
  // serveur est peut-être toujours active (pas de fausse déconnexion silencieuse).
  const logout = useCallback(async () => {
    try {
      await api.logout();
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 401)) throw error;
    }
    setState({ kind: 'login' });
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({ state, refresh, login, setup, logout }),
    [state, refresh, login, setup, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
