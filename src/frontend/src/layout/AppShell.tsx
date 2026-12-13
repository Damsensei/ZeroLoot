import { useState } from 'react';
import { NavLink, Outlet } from 'react-router';
import { ApiError } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import { ThemeToggle } from '../theme/ThemeToggle';

const NAV_ITEMS = [
  { to: '/', label: 'Tableau de bord', end: true },
  { to: '/offers', label: 'Offres', end: false },
  { to: '/settings', label: 'Paramètres', end: false },
  { to: '/system', label: 'Système', end: false },
];

export function AppShell() {
  const { state, logout } = useAuth();
  const username = state.kind === 'authenticated' ? state.username : null;
  const [logoutError, setLogoutError] = useState<string | null>(null);
  const [loggingOut, setLoggingOut] = useState(false);

  async function handleLogout() {
    setLogoutError(null);
    setLoggingOut(true);
    try {
      await logout();
    } catch (error) {
      const detail = error instanceof ApiError ? error.message : 'Erreur inattendue.';
      setLogoutError(`Déconnexion impossible, vous êtes toujours connecté : ${detail}`);
      setLoggingOut(false);
    }
  }

  return (
    <div className="shell">
      <a className="skip-link" href="#main">
        Aller au contenu
      </a>
      <header className="header">
        <div className="brand">ZeroLoot</div>
        <nav aria-label="Navigation principale" className="nav">
          {NAV_ITEMS.map((item) => (
            <NavLink key={item.to} to={item.to} end={item.end} className="nav-link">
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="header-actions">
          <ThemeToggle />
          {username && (
            <span className="user" aria-label="Utilisateur connecté">
              {username}
            </span>
          )}
          <button type="button" className="button" disabled={loggingOut} onClick={() => void handleLogout()}>
            Se déconnecter
          </button>
        </div>
      </header>
      <main id="main" className="content" tabIndex={-1}>
        {logoutError && (
          <p role="alert" className="alert alert-error">
            {logoutError}
          </p>
        )}
        <Outlet />
      </main>
    </div>
  );
}
