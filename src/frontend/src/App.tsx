import { Route, Routes } from 'react-router';
import { AuthGate } from './auth/AuthGate';
import { AuthProvider } from './auth/AuthProvider';
import { AppShell } from './layout/AppShell';
import { DashboardPage } from './pages/DashboardPage';
import { NotFoundPage } from './pages/NotFoundPage';
import { OffersPage } from './pages/OffersPage';
import { SettingsPage } from './pages/SettingsPage';
import { SystemPage } from './pages/SystemPage';
import { ThemeProvider } from './theme/ThemeProvider';

/** Application root. The router is provided by the caller (BrowserRouter in main, MemoryRouter in tests). */
export function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <AuthGate>
          <Routes>
            <Route element={<AppShell />}>
              <Route index element={<DashboardPage />} />
              <Route path="offers" element={<OffersPage />} />
              <Route path="settings" element={<SettingsPage />} />
              <Route path="system" element={<SystemPage />} />
              <Route path="*" element={<NotFoundPage />} />
            </Route>
          </Routes>
        </AuthGate>
      </AuthProvider>
    </ThemeProvider>
  );
}
