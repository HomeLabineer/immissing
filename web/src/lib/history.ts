import type { HistoryEntry, HistoryKind, HistoryStatus, Message, User } from './types.ts';
import type { Color } from '@immich/ui';

/** Everything that went out for one decision: one alert can reach several people and channels */
export type HistoryGroup = { key: string; at: Date; kind: HistoryKind; about: string; personId: string | null; rows: HistoryEntry[] };

export const kindLabels: Record<HistoryKind, string> = {
  alert: 'Alert',
  reminder: 'Reminder',
  ignored: 'Reminders ignored',
  connected: 'Phone connected',
  noPhotos: 'Connected, no photos',
  allClear: 'All clear',
  test: 'Test',
  quietPhone: 'Quiet phone',
  problem: 'Problem',
  recovered: 'Fixed',
  undelivered: "Couldn't reach",
  update: 'Update',
  summary: 'Weekly summary',
};

export const statusLooks: Record<HistoryStatus, { label: string; color: Color }> = {
  sent: { label: 'Sent', color: 'success' },
  failed: { label: 'Failed', color: 'danger' },
  held: { label: 'Held', color: 'warning' },
  skipped: { label: 'Skipped', color: 'secondary' },
  queued: { label: 'Queued', color: 'secondary' },
};

export const statusOf = (entry: HistoryEntry): HistoryStatus => entry.status ?? (entry.ok ? 'sent' : 'failed');

/** The title of a row: "Alert: Walt Brennan", or just the text for tests, fixes, updates and summaries */
export const title = (group: HistoryGroup) =>
  ['test', 'recovered', 'update', 'summary'].includes(group.kind) ? group.about : `${kindLabels[group.kind]}: ${group.about}`;

/** The worst thing that happened to any of its messages */
export const groupStatus = (group: HistoryGroup): HistoryStatus => {
  const order: HistoryStatus[] = ['failed', 'queued', 'held', 'skipped', 'sent'];
  return order.find((status) => group.rows.some((row) => statusOf(row) === status)) ?? 'sent';
};

/** What its messages said. The same text sent to several places is listed once. */
export const groupMessages = (group: HistoryGroup): { message: Message; to: string[] }[] => {
  const texts = new Map<string, { message: Message; to: string[] }>();
  for (const { message, to, channel } of group.rows) {
    if (!message) {
      continue;
    }
    const key = JSON.stringify([message.subject, message.body]);
    const text = texts.get(key) ?? { message, to: [] };
    text.to.push(channel ? `${to} by ${channel}` : to);
    texts.set(key, text);
  }
  return [...texts.values()];
};

export const groupHistory = (entries: HistoryEntry[], users: User[]): HistoryGroup[] => {
  const groups = new Map<string, HistoryGroup>();
  for (const entry of entries) {
    // Tests have no decision behind them; one click to several channels is still one row
    const key = entry.eventId != null ? `e${entry.eventId}` : entry.kind === 'test' ? `t${entry.about}${Math.round(entry.at.getTime() / 10_000)}` : entry.id;
    const personId = entry.personId ?? users.find(({ name }) => name === entry.about)?.id ?? null;
    const group = groups.get(key) ?? { key, at: entry.at, kind: entry.kind, about: entry.about, personId, rows: [] };
    group.rows.push(entry);
    if (entry.at > group.at) {
      group.at = entry.at;
    }
    groups.set(key, group);
  }
  return [...groups.values()].sort((a, b) => b.at.getTime() - a.at.getTime());
};
