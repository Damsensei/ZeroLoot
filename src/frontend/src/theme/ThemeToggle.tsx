import { useTheme } from './ThemeContext';

export function ThemeToggle() {
  const { theme, toggle } = useTheme();
  const next = theme === 'dark' ? 'clair' : 'sombre';
  return (
    <button
      type="button"
      className="button button-ghost"
      onClick={toggle}
      aria-label={`Passer au thème ${next}`}
      title={`Passer au thème ${next}`}
    >
      <span aria-hidden="true">{theme === 'dark' ? '☀' : '☾'}</span>
    </button>
  );
}
