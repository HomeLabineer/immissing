export type Unit = 'hours' | 'days' | 'weeks';
export type Duration = { amount: number; unit: Unit };
export type AdminAlerts = 'all' | 'ignored' | 'never';

export type Rules = {
  alertAfter: Duration;
  repeatEvery: Duration;
  /** 0 means keep going until uploads resume */
  maxRepeats: number;
  /** Phone back in contact but no photos: wait this long before saying so */
  backAfter: Duration;
  quietHours: boolean;
  quietFrom: string;
  quietTo: string;
  allClear: boolean;
  /** No longer used: a person is messaged only on their own verified channels */
  tellUser?: boolean;
};

/** One channel switched on for a person. It sends only once verified. */
export type Reach = {
  on: boolean;
  /** What the admin typed. Empty for email means their Immich address. */
  address: string;
  /** A secret address is saved on the server and not sent back */
  saved?: boolean;
  /** A test went out to the current address */
  tested?: boolean;
  testedAt?: string | null;
  /** The admin confirmed the test arrived */
  verified?: boolean;
  verifiedAt?: string | null;
};

/** What the admin hears about. Server-wide, not per person. */
export type AdminRules = {
  when: AdminAlerts;
  /** Used when "when" is "ignored" */
  ignoredAfter: number;
  allClear: boolean;
  /** One phone goes silent, even if the person's photos still arrive from another */
  quietPhones: boolean;
  /** immissing's own trouble: Immich unreachable, key refused, message not delivered */
  problems: boolean;
  /** One message a week on how everyone is doing, sent even when all is well */
  summary: boolean;
  /** 0 is Sunday */
  summaryDay: number;
  summaryTime: string;
};

export type User = {
  id: string;
  name: string;
  email: string;
  watch: boolean;
  items: number;
  /** null until the first upload seen after import */
  lastUpload: Date | null;
  watchedSince: Date;
  snoozedUntil: Date | null;
  /** Live mode: an alert went out and nothing has arrived since, even if it was sent early by hand */
  alerted?: boolean;
  remindersSent: number;
  /** null means "use the server defaults" */
  rules: Rules | null;
  /** Their own channels, by channel id. Without a verified one, their alerts go to the admin. */
  reach: Record<string, Reach>;
  /** Live mode: when the clock runs from, when that's earlier than watching (their last device contact) */
  quietSince?: Date | null;
  /** Their phone made contact again after the alert, and no photos have arrived since */
  backSince?: Date | null;
};

/** One sign-in to Immich. Immich has no lasting device ID, so signing in again makes a new one. */
export type Device = {
  id: string;
  userId: string;
  kind: 'phone' | 'browser';
  /** As Immich gives it: a model code for phones, the browser's name otherwise */
  model: string;
  system: string;
  /** null for browsers */
  appVersion: string | null;
  signedIn: Date;
  lastSeen: Date;
  /** Immich no longer lists it: signed out, or unused for 90 days */
  gone: boolean;
  /** The admin's own name for it, empty when not set */
  nickname: string;
};

export type DeviceStatusKey = 'connected' | 'quiet' | 'gone' | 'browser';

export type ChannelType =
  | 'email'
  | 'ntfy'
  | 'gotify'
  | 'pushover'
  | 'telegram'
  | 'discord'
  | 'slack'
  | 'matrix'
  | 'webhook'
  | 'other';

export type Channel = {
  id: string;
  type: ChannelType;
  name: string;
  enabled: boolean;
  config: Record<string, string>;
  adminAddress: string;
  /** Send admin alerts through this channel */
  adminOn: boolean;
  lastTest: { ok: boolean; at: Date } | null;
  /** Secret fields saved on the server and not sent back: config keys, or "admin" */
  saved?: string[];
};

export type MessageKind = 'alert' | 'reminder' | 'connected' | 'noPhotos' | 'allClear';
export type Audience = 'user' | 'admin';
export type Message = { subject: string; body: string };
export type MessageSet = Record<Audience, Record<MessageKind, Message>>;

export type HistoryKind = MessageKind | 'test' | 'ignored' | 'quietPhone' | 'problem' | 'recovered' | 'undelivered' | 'update' | 'summary';
export type HistoryStatus = 'sent' | 'failed' | 'held' | 'skipped' | 'queued';

export type HistoryEntry = {
  id: string;
  at: Date;
  kind: HistoryKind;
  about: string;
  to: string;
  channel: string;
  ok: boolean;
  error?: string;
  /** Live mode: what happened to it. The demo only uses ok. */
  status?: HistoryStatus;
  /** Live mode: rows from one decision share this */
  eventId?: number | null;
  personId?: string | null;
  /** Failed, and immissing will try again */
  retrying?: boolean;
  /** The text as it was sent. Missing when nothing went out. */
  message?: Message | null;
};

/** What GitHub said about the latest release */
export type UpdateCheck = { latest: string; newer: boolean };

/** How the server is doing. Only in live mode. */
export type ServerStatus = {
  version: string;
  connected: boolean;
  keyFromSecret: boolean;
  urlFromEnv: boolean;
  lastCheck: Date | null;
  problem: string | null;
  outageSince: Date | null;
  immichVersion: string | null;
  checkEveryMinutes: number;
  helpUrl: string;
  defaultHelpUrl: string;
  /** Who messages tell people to ask; empty means Immich's admin account */
  helpContact: { name: string; email: string };
  immichAdmin: { name: string; email: string };
  updateCheck: boolean;
  /** The last answer, null before the first check */
  update: UpdateCheck | null;
};

export type StatusKey = 'off' | 'snoozed' | 'overdue' | 'noPhone' | 'waiting' | 'quiet' | 'ok';
