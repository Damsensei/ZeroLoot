import { type FormEvent, useId, useState } from 'react';
import { api } from '../api/client';
import type { NotificationSettings } from '../api/types';
import { WEEKDAY_LABELS } from '../components/labels';
import { errorMessage } from '../components/errors';

const HOURS = Array.from({ length: 24 }, (_, h) => h);

interface WeeklySummaryFormProps {
  settings: NotificationSettings;
  onSaved: (settings: NotificationSettings) => void;
}

/** Day and hour of the weekly summary; the time zone is server-side (TZ) and read-only. */
export function WeeklySummaryForm({ settings, onSaved }: WeeklySummaryFormProps) {
  const ids = useId();
  const [day, setDay] = useState(settings.weekly_summary_day);
  const [hour, setHour] = useState(settings.weekly_summary_hour);
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState<{ tone: 'info' | 'error'; text: string } | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setFeedback(null);
    try {
      const saved = await api.updateNotificationSettings({ weekly_summary_day: day, weekly_summary_hour: hour });
      onSaved(saved);
      setFeedback({ tone: 'info', text: 'Réglages du résumé hebdomadaire enregistrés.' });
    } catch (error) {
      setFeedback({ tone: 'error', text: `Impossible d’enregistrer les réglages : ${errorMessage(error)}` });
    }
    setSaving(false);
  }

  return (
    <form className="subsection" aria-labelledby={`${ids}-title`} onSubmit={(e) => void handleSubmit(e)}>
      <h3 id={`${ids}-title`}>Résumé hebdomadaire</h3>
      {feedback && (
        <p role={feedback.tone === 'error' ? 'alert' : 'status'} className={`alert alert-${feedback.tone}`}>
          {feedback.text}
        </p>
      )}
      <div className="filters">
        <div className="field">
          <label htmlFor={`${ids}-day`}>Jour</label>
          <select id={`${ids}-day`} value={day} onChange={(e) => setDay(Number(e.target.value))}>
            {WEEKDAY_LABELS.map((label, index) => (
              <option key={label} value={index}>
                {label}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor={`${ids}-hour`}>Heure</label>
          <select id={`${ids}-hour`} value={hour} onChange={(e) => setHour(Number(e.target.value))}>
            {HOURS.map((h) => (
              <option key={h} value={h}>
                {`${String(h).padStart(2, '0')} h`}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor={`${ids}-tz`}>Fuseau horaire</label>
          <input id={`${ids}-tz`} type="text" readOnly value={settings.timezone} />
        </div>
        <button type="submit" className="button button-primary" disabled={saving}>
          Enregistrer
        </button>
      </div>
      <p className="muted small">Le fuseau horaire se règle côté serveur (variable TZ).</p>
    </form>
  );
}
