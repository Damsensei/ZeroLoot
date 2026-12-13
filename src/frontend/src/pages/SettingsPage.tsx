import { useTheme } from '../theme/ThemeContext';
import type { ThemePreference } from '../theme/theme';

const THEME_OPTIONS: { value: ThemePreference; label: string }[] = [
  { value: 'light', label: 'Clair' },
  { value: 'dark', label: 'Sombre' },
  { value: 'system', label: 'Système (suit le système d’exploitation)' },
];

export function SettingsPage() {
  const { preference, setPreference } = useTheme();

  return (
    <section aria-labelledby="settings-title">
      <h1 id="settings-title">Paramètres</h1>

      <div className="card">
        <fieldset className="fieldset">
          <legend>Thème de l’interface</legend>
          {THEME_OPTIONS.map((option) => (
            <label key={option.value} className="radio">
              <input
                type="radio"
                name="theme"
                value={option.value}
                checked={preference === option.value}
                onChange={() => setPreference(option.value)}
              />
              {option.label}
            </label>
          ))}
          <p className="muted">Préférence enregistrée dans ce navigateur.</p>
        </fieldset>
      </div>

      <div className="card">
        <h2>Plateformes</h2>
        <p className="muted">La configuration des plateformes arrivera dans une prochaine phase.</p>
      </div>
      <div className="card">
        <h2>Notifications</h2>
        <p className="muted">Les canaux de notification arriveront dans une prochaine phase.</p>
      </div>
    </section>
  );
}
