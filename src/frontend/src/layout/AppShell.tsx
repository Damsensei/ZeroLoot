import { NavLink, Outlet } from 'react-router';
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
          <button type="button" className="button" onClick={() => void logout()}>
            Se déconnecter
          </button>
        </div>
      </header>
      <main id="main" className="content" tabIndex={-1}>
        <Outlet />
      </main>
    </div>
  );
}
