import { describe, expect, it } from 'vitest';
import { formatDuration, offerCountdown } from './time';

const NOW = new Date('2026-12-13T12:00:00Z');
const MIN = 60_000;
const HOUR = 60 * MIN;
const DAY = 24 * HOUR;

describe('formatDuration', () => {
  it.each([
    [30_000, 'moins d’une minute'],
    [MIN, '1 min'],
    [45 * MIN + 59_000, '45 min'],
    [HOUR, '1 h'],
    [3 * HOUR + 12 * MIN, '3 h 12 min'],
    [DAY, '1 j'],
    [2 * DAY + 4 * HOUR + 59 * MIN, '2 j 4 h'],
  ])('%d ms → %s', (ms, expected) => {
    expect(formatDuration(ms)).toBe(expected);
  });
});

describe('offerCountdown (fixed clock)', () => {
  const at = (ms: number) => new Date(NOW.getTime() + ms).toISOString();

  it('counts down to the end of an active offer', () => {
    expect(offerCountdown({ status: 'active', starts_at: at(-DAY), ends_at: at(2 * DAY + 4 * HOUR) }, NOW)).toBe(
      'se termine dans 2 j 4 h',
    );
  });

  it('says the end date is unknown when ends_at is null', () => {
    expect(offerCountdown({ status: 'active', starts_at: null, ends_at: null }, NOW)).toBe('date de fin inconnue');
  });

  it('counts down to the start of an upcoming offer', () => {
    expect(offerCountdown({ status: 'upcoming', starts_at: at(5 * HOUR + 30 * MIN), ends_at: at(8 * DAY) }, NOW)).toBe(
      'commence dans 5 h 30 min',
    );
  });

  it('handles an upcoming offer without start date', () => {
    expect(offerCountdown({ status: 'upcoming', starts_at: null, ends_at: null }, NOW)).toBe('date de début inconnue');
  });

  it('reports a finished offer, even when the server status is stale', () => {
    expect(offerCountdown({ status: 'active', starts_at: null, ends_at: at(-MIN) }, NOW)).toBe('terminée');
    expect(offerCountdown({ status: 'expired', starts_at: null, ends_at: null }, NOW)).toBe('terminée');
  });

  it('switches from upcoming to running once the start date is reached', () => {
    expect(offerCountdown({ status: 'upcoming', starts_at: at(-MIN), ends_at: at(HOUR) }, NOW)).toBe(
      'se termine dans 1 h',
    );
  });
});
