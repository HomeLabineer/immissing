import type { Duration, Unit } from './types.ts';

const unitHours: Record<Unit, number> = { hours: 1, days: 24, weeks: 168 };

export const toHours = ({ amount, unit }: Duration) => amount * unitHours[unit];

/** "3 days", "1 week" */
export const inWords = ({ amount, unit }: Duration) => `${amount} ${amount === 1 ? unit.slice(0, -1) : unit}`;

export const daysBetween = (from: Date, to: Date) => Math.floor((to.getTime() - from.getTime()) / 86_400_000);

/** A date as messages write it: in English, and in the server's time zone rather than the browser's */
export const messageDate = (date: Date, timeZone: string) =>
  date.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric', timeZone });

export const shortDate = (date: Date) =>
  date.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' });

/** "Feb 21, 2026" */
export const fullDate = (date: Date) => date.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });

export const dateTime = (date: Date) =>
  date.toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });

const relative = new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' });

/** "2 hours ago", "yesterday", "6 days ago" */
export const timeAgo = (date: Date, now: Date) => {
  const minutes = Math.round((date.getTime() - now.getTime()) / 60_000);
  if (Math.abs(minutes) < 60) {
    return relative.format(minutes, 'minute');
  }
  const hours = Math.trunc(minutes / 60);
  return Math.abs(hours) < 24 ? relative.format(hours, 'hour') : relative.format(Math.trunc(hours / 24), 'day');
};
