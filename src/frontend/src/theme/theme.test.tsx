import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { STATUS_AUTHENTICATED, mockFetch, renderApp } from '../test/utils';
import { THEME_STORAGE_KEY } from './theme';

function stubColorScheme(dark: boolean) {
  vi.stubGlobal(
    'matchMedia',
    vi.fn((query: string) => ({
      matches: dark && query === '(prefers-color-scheme: dark)',
      media: query,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    })),
  );
}

const html = () => document.documentElement;

describe('theme', () => {
  it('follows the system preference by default', async () => {
    stubColorScheme(true);
    mockFetch({ 'GET /api/v1/auth/status': { status: 200, body: STATUS_AUTHENTICATED } });
    renderApp();
    await screen.findByRole('navigation', { name: 'Navigation principale' });
    expect(html()).toHaveAttribute('data-theme', 'dark');
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBeNull();
  });

  it('toggle switches the theme, sets the <html> attribute and persists it', async () => {
    stubColorScheme(false);
    mockFetch({ 'GET /api/v1/auth/status': { status: 200, body: STATUS_AUTHENTICATED } });
    renderApp();
    expect(html()).toHaveAttribute('data-theme', 'light');

    await userEvent.click(await screen.findByRole('button', { name: 'Passer au thème sombre' }));
    expect(html()).toHaveAttribute('data-theme', 'dark');
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe('dark');

    await userEvent.click(screen.getByRole('button', { name: 'Passer au thème clair' }));
    expect(html()).toHaveAttribute('data-theme', 'light');
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe('light');
  });

  it('restores the stored preference over the system one', async () => {
    stubColorScheme(true);
    window.localStorage.setItem(THEME_STORAGE_KEY, 'light');
    mockFetch({ 'GET /api/v1/auth/status': { status: 200, body: STATUS_AUTHENTICATED } });
    renderApp();
    await screen.findByRole('navigation', { name: 'Navigation principale' });
    expect(html()).toHaveAttribute('data-theme', 'light');
  });

  it('settings page offers clair / sombre / système and persists the choice', async () => {
    stubColorScheme(true);
    mockFetch({ 'GET /api/v1/auth/status': { status: 200, body: STATUS_AUTHENTICATED } });
    renderApp('/settings');
    const user = userEvent.setup();

    expect(await screen.findByRole('radio', { name: /^Système/ })).toBeChecked();
    await user.click(screen.getByRole('radio', { name: 'Clair' }));
    expect(html()).toHaveAttribute('data-theme', 'light');
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe('light');

    await user.click(screen.getByRole('radio', { name: /^Système/ }));
    expect(html()).toHaveAttribute('data-theme', 'dark');
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe('system');
  });
});
