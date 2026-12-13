import { createContext, useContext } from 'react';
import type { Credentials } from '../api/types';

export type AuthState =
  | { kind: 'loading' }
  | { kind: 'error'; message: string }
  | { kind: 'setup' }
  | { kind: 'login'; sessionExpired?: boolean }
  | { kind: 'authenticated'; username: string };

export interface AuthContextValue {
  state: AuthState;
  refresh: () => Promise<void>;
  login: (credentials: Credentials) => Promise<void>;
  setup: (credentials: Credentials) => Promise<void>;
  logout: () => Promise<void>;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error('useAuth must be used inside <AuthProvider>');
  return value;
}
