import { toastManager } from '@immich/ui';
import { api } from './api.ts';
import { channelDefs } from './channels.ts';
import { daysBetween, inWords, messageDate, shortDate, toHours } from './format.ts';
import { defaultHelpUrl, defaultMessages, fill, withDefaults } from './messages.ts';
import type { AdminRules, Audience, Channel, Device, DeviceStatusKey, HistoryEntry, Message, MessageKind, MessageSet, Rules, ServerStatus, StatusKey, User } from './types.ts';

/** `npm run dev` shows made-up people; the real build talks to the server */
export const demo = import.meta.env.VITE_DEMO === '1';

const HOUR = 3_600_000;
const DAY = 24 * HOUR;
const now = new Date();
const ago = (days: number, hours = 0) => new Date(now.getTime() - days * DAY - hours * HOUR);

export const defaultRules = (): Rules => ({
  alertAfter: { amount: 3, unit: 'days' },
  repeatEvery: { amount: 2, unit: 'days' },
  maxRepeats: 3,
  backAfter: { amount: 2, unit: 'days' },
  quietHours: true,
  quietFrom: '21:00',
  quietTo: '08:00',
  allClear: true,
});

const user = (partial: Partial<User> & Pick<User, 'id' | 'name' | 'email'>): User => ({
  watch: true,
  items: 0,
  lastUpload: null,
  watchedSince: ago(40),
  snoozedUntil: null,
  remindersSent: 0,
  rules: null,
  reach: {},
  ...partial,
});

// Everyone and everything below is made up.
const demoUsers = (): User[] => [
  user({ id: 'june', name: 'June Castell', email: 'june@example.com', items: 4120, lastUpload: null, watchedSince: ago(1) }),
  user({ id: 'maya', name: 'Maya Lindqvist', email: 'maya@example.com', items: 18_204, lastUpload: ago(6, 2), remindersSent: 1, backSince: ago(0, 20), reach: { ntfy: { on: true, address: 'maya-photos', tested: true, verified: true } } }),
  user({ id: 'theo', name: 'Theo Okafor', email: 'theo@example.com', items: 9431, lastUpload: ago(2, 9) }),
  user({ id: 'rosa', name: 'Rosa Delgado', email: 'rosa@example.com', items: 31_877, lastUpload: ago(0, 2), reach: { ntfy: { on: true, address: 'rosa-photos', tested: true, verified: true } } }),
  user({ id: 'walt', name: 'Walt Brennan', email: 'walt@example.com', items: 2210, lastUpload: null, watchedSince: ago(9), remindersSent: 2, reach: { email: { on: true, address: '', tested: true } } }),
  user({ id: 'ines', name: 'Ines Moreau', email: 'ines@example.com', items: 12_650, lastUpload: ago(5), snoozedUntil: ago(-9) }),
  user({
    id: 'kit',
    name: 'Kit Nakamura',
    email: 'kit@example.com',
    items: 764,
    lastUpload: ago(8),
    rules: { ...defaultRules(), alertAfter: { amount: 2, unit: 'weeks' } },
  }),
  user({ id: 'guest', name: 'Cabin Guests', email: 'cabin@example.com', items: 96, watch: false }),
  user({ id: 'admin', name: 'Server Admin', email: 'admin@example.com', watch: false }),
];

const device = (partial: Partial<Device> & Pick<Device, 'id' | 'userId' | 'model' | 'system' | 'signedIn' | 'lastSeen'>): Device => ({
  kind: 'phone',
  appVersion: partial.kind === 'browser' ? null : '3.4.3',
  gone: false,
  nickname: '',
  ...partial,
});

const demoDevices = (): Device[] => [
  device({ id: 'd1', userId: 'maya', model: 'iPhone17,1', system: 'iOS', signedIn: ago(210), lastSeen: ago(0, 3) }),
  device({ id: 'd2', userId: 'maya', kind: 'browser', model: 'Safari', system: 'macOS', signedIn: ago(64), lastSeen: ago(21) }),
  device({ id: 'd3', userId: 'theo', model: 'Pixel 9', system: 'Android', signedIn: ago(130), lastSeen: ago(0, 1) }),
  device({ id: 'd4', userId: 'rosa', model: 'SM-S928U', system: 'Android', signedIn: ago(95), lastSeen: ago(0, 0.2), nickname: "Rosa's phone" }),
  device({ id: 'd5', userId: 'rosa', model: 'SM-A546U', system: 'Android', signedIn: ago(300), lastSeen: ago(16), nickname: 'Work phone' }),
  device({ id: 'd6', userId: 'rosa', kind: 'browser', model: 'Firefox', system: 'Windows', signedIn: ago(40), lastSeen: ago(2) }),
  device({ id: 'd7', userId: 'walt', model: 'moto g power (2022)', system: 'Android', appVersion: '3.1.0', signedIn: ago(180), lastSeen: ago(12) }),
  device({ id: 'd8', userId: 'ines', model: 'iPhone15,4', system: 'iOS', signedIn: ago(88), lastSeen: ago(4) }),
  device({ id: 'd9', userId: 'ines', model: 'iPhone12,1', system: 'iOS', appVersion: '3.0.2', signedIn: ago(400), lastSeen: ago(89), gone: true, nickname: 'Old iPhone' }),
  device({ id: 'd10', userId: 'kit', model: 'Pixel 7a', system: 'Android', signedIn: ago(35), lastSeen: ago(1) }),
  device({ id: 'd11', userId: 'guest', kind: 'browser', model: 'Chrome', system: 'Chrome OS', signedIn: ago(30), lastSeen: ago(26) }),
  device({ id: 'd12', userId: 'admin', kind: 'browser', model: 'Firefox', system: 'Linux', signedIn: ago(50), lastSeen: ago(0, 0.1) }),
];

const demoChannels = (): Channel[] => [
  {
    id: 'email',
    type: 'email',
    name: 'Family email',
    enabled: true,
    config: { host: 'smtp.example.com', port: '587', security: 'starttls', username: 'photos', password: 'saved', from: 'immissing <photos@example.com>' },
    adminAddress: 'admin@example.com',
    adminOn: true,
    lastTest: { ok: true, at: ago(12) },
  },
  {
    id: 'ntfy',
    type: 'ntfy',
    name: 'Home ntfy',
    enabled: true,
    config: { server: 'https://ntfy.example.com', token: 'saved' },
    adminAddress: 'homelab',
    adminOn: true,
    lastTest: { ok: true, at: ago(12) },
  },
  {
    id: 'discord',
    type: 'discord',
    name: 'Homelab Discord',
    enabled: false,
    config: {},
    adminAddress: 'https://discord.com/api/webhooks/demo',
    adminOn: true,
    lastTest: { ok: false, at: ago(3) },
  },
];

let nextId = 1;
const entry = (partial: Omit<HistoryEntry, 'id'>): HistoryEntry => ({ id: `h${nextId++}`, message: demoText(partial), ...partial });

/** What a made-up history row said */
const demoText = ({ at, kind, about, to, channel }: Omit<HistoryEntry, 'id'>): Message | null => {
  if (kind === 'test') {
    return { subject: 'immissing test', body: `This is a test from immissing. If you can read it, ${channel} works.` };
  }
  if (kind !== 'alert' && kind !== 'reminder' && kind !== 'connected' && kind !== 'noPhotos' && kind !== 'allClear') {
    return null;
  }
  const days = kind === 'alert' ? 3 : 5;
  const text = defaultMessages()[to === 'Admin' ? 'admin' : 'user'][kind];
  const values = {
    name: to === 'Admin' ? about : about.split(' ')[0],
    days: String(days),
    last_upload: shortDate(new Date(at.getTime() - days * DAY)),
    app_last_seen: shortDate(new Date(at.getTime() - days * DAY)),
    repeat_number: '1',
    phone_note: '',
    help_url: defaultHelpUrl,
    admin_contact: 'Admin (admin@example.com)',
  };
  return { subject: fill(text.subject, values), body: fill(text.body, values) };
};

const demoHistory = (): HistoryEntry[] => [
  entry({ eventId: 2, at: ago(0, 20), kind: 'connected', about: 'Maya Lindqvist', to: 'maya-photos', channel: 'Home ntfy', ok: true }),
  entry({ eventId: 2, at: ago(0, 20), kind: 'connected', about: 'Maya Lindqvist', to: 'Admin', channel: 'Home ntfy', ok: true }),
  entry({ eventId: 1, at: ago(1, 1), kind: 'reminder', about: 'Maya Lindqvist', to: 'maya@example.com', channel: 'Family email', ok: true }),
  entry({ eventId: 1, at: ago(1, 1), kind: 'reminder', about: 'Maya Lindqvist', to: 'maya-photos', channel: 'Home ntfy', ok: true }),
  entry({ eventId: 1, at: ago(1, 1), kind: 'reminder', about: 'Maya Lindqvist', to: 'Admin', channel: 'Home ntfy', ok: true }),
  entry({ at: ago(2, 4), kind: 'reminder', about: 'Walt Brennan', to: 'walt@example.com', channel: 'Family email', ok: true }),
  entry({ at: ago(3), kind: 'test', about: 'Test message', to: 'Admin', channel: 'Homelab Discord', ok: false, error: 'Discord answered 404: this webhook no longer exists' }),
  entry({ at: ago(3, 2), kind: 'alert', about: 'Maya Lindqvist', to: 'maya@example.com', channel: 'Family email', ok: true }),
  entry({ at: ago(4, 4), kind: 'reminder', about: 'Walt Brennan', to: 'walt@example.com', channel: 'Family email', ok: true }),
  entry({ at: ago(6, 4), kind: 'alert', about: 'Walt Brennan', to: 'walt@example.com', channel: 'Family email', ok: true }),
  entry({ at: ago(11), kind: 'allClear', about: 'Rosa Delgado', to: 'rosa@example.com', channel: 'Family email', ok: true }),
  entry({ at: ago(12), kind: 'test', about: 'Test message', to: 'Admin', channel: 'Family email', ok: true }),
];

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Json = Record<string, any>;
type Piece = { key: string; json: string; save: () => Promise<unknown> };
const date = (value: string | null | undefined) => (value ? new Date(value) : null);
/** Typed, or saved on the server and not sent back */
export const hasAdminAddress = (channel: Channel) => !!channel.adminAddress.trim() || !!channel.saved?.includes('admin');

/** Channels as saved, without what only the server sets */
const channelsJson = (channels: Channel[]) => JSON.stringify(channels.map((c) => ({ ...c, lastTest: undefined, saved: undefined })));

class Store {
  now = $state(now);
  users = $state<User[]>(demo ? demoUsers() : []);
  devices = $state<Device[]>(demo ? demoDevices() : []);
  rules = $state<Rules>(defaultRules());
  admin = $state<AdminRules>({ when: 'all', ignoredAfter: 2, allClear: true, quietPhones: false, problems: true, summary: false, summaryDay: 0, summaryTime: '09:00' });
  channels = $state<Channel[]>(demo ? demoChannels() : []);
  /** Wording used unless a channel has its own */
  messages = $state<MessageSet>(defaultMessages());
  /** A channel's own wording, by channel id */
  channelMessages = $state<Record<string, MessageSet>>({});
  history = $state<HistoryEntry[]>(demo ? demoHistory() : []);
  immichUrl = $state(demo ? 'https://photos.example.com' : '');
  timeZone = $state(Intl.DateTimeFormat().resolvedOptions().timeZone);
  /** Live mode only */
  server = $state<ServerStatus | null>(null);
  username = $state('');
  loaded = $state(demo);

  /** Where {help_url} points. Empty means Immich's own backup page. */
  helpUrl = $state('');
  /** Ask GitHub once a day whether there is a newer immissing. Off unless the admin turns it on. */
  updateCheck = $state(false);
  /** Who messages tell people to ask. Empty means Immich's admin account. */
  helpContact = $state({ name: '', email: '' });

  /** Immich's admin account: the default help contact */
  get immichAdmin(): { name: string; email: string } {
    return demo ? { name: 'Server Admin', email: 'admin@example.com' } : (this.server?.immichAdmin ?? { name: '', email: '' });
  }

  /** "Sam Example (sam@example.com)", from Settings or else Immich's admin account */
  get contact(): { name: string; email: string; text: string } {
    const own = this.helpContact.name.trim() || this.helpContact.email.trim();
    const { name, email } = own ? { name: this.helpContact.name.trim(), email: this.helpContact.email.trim() } : this.immichAdmin;
    return { name, email, text: name && email ? `${name} (${email})` : name || email || 'your Immich admin' };
  }
  /** For the header: whether the last change reached the server */
  saveState = $state<'idle' | 'saving' | 'saved' | 'failed'>('idle');

  /** Test buttons send for real in live mode, and pretend in the demo */
  get canSend(): boolean {
    return true;
  }

  // Live mode: load from the server, and save every change back -----------------

  /** What was last saved, per piece, so only real changes go to the server */
  #saved = new Map<string, string>();
  #timer: ReturnType<typeof setTimeout> | undefined;

  apply(state: Json) {
    this.now = new Date(state.now);
    this.server = { ...state.status, lastCheck: date(state.status.lastCheck), outageSince: date(state.status.outageSince) };
    this.username = state.username;
    this.users = state.users.map((u: Json) => ({
      ...u,
      lastUpload: date(u.lastUpload),
      watchedSince: new Date(u.watchedSince),
      snoozedUntil: date(u.snoozedUntil),
      quietSince: date(u.quietSince),
      backSince: date(u.backSince),
    }));
    this.devices = state.devices.map((d: Json) => ({ ...d, signedIn: new Date(d.signedIn), lastSeen: new Date(d.lastSeen) }));
    this.rules = state.rules;
    this.admin = state.admin;
    this.channels = state.channels.map((c: Json) => ({ ...c, lastTest: c.lastTest ? { ok: c.lastTest.ok, at: new Date(c.lastTest.at) } : null }));
    this.messages = state.messages ? withDefaults(state.messages) : defaultMessages();
    this.channelMessages = Object.fromEntries(Object.entries((state.channelMessages ?? {}) as Record<string, MessageSet>).map(([id, set]) => [id, withDefaults(set)]));
    this.history = state.history.map((h: Json) => ({ ...h, at: new Date(h.at) }));
    this.immichUrl = state.immichUrl;
    this.timeZone = state.timeZone;
    this.helpUrl = state.status.helpUrl ?? '';
    this.updateCheck = state.status.updateCheck ?? false;
    this.helpContact = state.status.helpContact ?? { name: '', email: '' };
    this.#saved = new Map(this.#pieces().map(({ key, json }) => [key, json]));
    this.loaded = true;
  }

  async load() {
    this.apply(await api.get('/api/state'));
  }

  async refresh() {
    this.apply(await api.post('/api/refresh'));
  }

  #pieces(): Piece[] {
    const pieces: Piece[] = [
      ...this.users.map((u) => {
        const reach = Object.fromEntries(Object.entries(u.reach).map(([id, { on, address }]) => [id, { on, address }]));
        const body = { watch: u.watch, snoozedUntil: u.snoozedUntil?.toISOString() ?? null, rules: u.rules, reach };
        return { key: `user:${u.id}`, json: JSON.stringify(body), save: () => api.put(`/api/users/${encodeURIComponent(u.id)}`, body) };
      }),
      ...this.devices.map((d) => ({
        key: `device:${d.id}`,
        json: d.nickname,
        save: () => api.put(`/api/devices/${encodeURIComponent(d.id)}`, { nickname: d.nickname }),
      })),
      { key: 'rules', json: JSON.stringify(this.rules), save: () => api.put('/api/rules', this.rules) },
      { key: 'admin', json: JSON.stringify(this.admin), save: () => api.put('/api/admin', this.admin) },
      {
        key: 'channels',
        json: channelsJson(this.channels),
        save: async () => {
          const out = await api.put<Json[]>('/api/channels', { channels: this.channels });
          // Typed secrets leave the browser's memory; the server keeps them
          this.channels = out.map((c) => ({ ...c, lastTest: c.lastTest ? { ok: c.lastTest.ok, at: new Date(c.lastTest.at) } : null })) as Channel[];
          this.#saved.set('channels', channelsJson(this.channels));
        },
      },
      {
        key: 'messages',
        json: JSON.stringify([this.messages, this.channelMessages]),
        save: () => api.put('/api/messages', { messages: this.messages, channelMessages: this.channelMessages }),
      },
      { key: 'timeZone', json: this.timeZone, save: () => api.put('/api/settings', { timeZone: this.timeZone }) },
      { key: 'helpUrl', json: this.helpUrl, save: () => api.put('/api/settings', { helpUrl: this.helpUrl }) },
      { key: 'updateCheck', json: String(this.updateCheck), save: () => api.put('/api/settings', { updateCheck: this.updateCheck }) },
      { key: 'helpContact', json: JSON.stringify(this.helpContact), save: () => api.put('/api/settings', { helpContact: this.helpContact }) },
    ];
    return pieces;
  }

  /** Watches everything the pages can change and saves it, a moment after the last edit */
  startSync() {
    return $effect.root(() => {
      $effect(() => {
        const pieces = this.#pieces();
        const ids = new Set(this.devices.map(({ id }) => id));
        clearTimeout(this.#timer);
        this.#timer = setTimeout(() => void this.#push(pieces, ids), 400);
      });
    });
  }

  /** Saves any change right now, before something that needs it on the server */
  async flush() {
    clearTimeout(this.#timer);
    await this.#push(this.#pieces(), new Set(this.devices.map(({ id }) => id)));
  }

  /** Runs a test send, then reloads so History and the channel's last test show it */
  async test(path: string): Promise<{ channel: string; ok: boolean; error: string }[]> {
    await this.flush();
    const { results } = await api.post<{ results: { channel: string; ok: boolean; error: string }[] }>(path);
    await this.load();
    return results;
  }

  async #push(pieces: Piece[], deviceIds: Set<string>) {
    const jobs: Promise<unknown>[] = [];
    for (const piece of pieces) {
      if (this.#saved.get(piece.key) === piece.json) {
        continue;
      }
      this.#saved.set(piece.key, piece.json);
      jobs.push(piece.save());
    }
    for (const key of this.#saved.keys()) {
      const id = key.startsWith('device:') ? key.slice(7) : null;
      if (id && !deviceIds.has(id)) {
        this.#saved.delete(key);
        jobs.push(api.delete(`/api/devices/${encodeURIComponent(id)}`));
      }
    }
    if (jobs.length === 0) {
      return;
    }
    this.saveState = 'saving';
    const results = await Promise.allSettled(jobs);
    const failed = results.find((r): r is PromiseRejectedResult => r.status === 'rejected');
    this.saveState = failed ? 'failed' : 'saved';
    if (failed) {
      toastManager.danger({ title: "Couldn't save", description: String(failed.reason?.message ?? failed.reason) });
    }
  }

  rulesFor(person: User): Rules {
    return person.rules ?? this.rules;
  }

  /** The moment the clock runs from: the last upload, their last device contact if that's earlier, or when watching began */
  since(person: User): Date {
    return person.lastUpload ?? person.quietSince ?? person.watchedSince;
  }

  /** At least one phone is signed in to Immich for them */
  phoneSignedIn(person: User): boolean {
    return this.devices.some(({ userId, kind, gone }) => userId === person.id && kind === 'phone' && !gone);
  }

  alertDue(person: User): Date {
    return new Date(this.since(person).getTime() + toHours(this.rulesFor(person).alertAfter) * HOUR);
  }

  status(person: User): StatusKey {
    if (!person.watch) {
      return 'off';
    }
    if (person.snoozedUntil && person.snoozedUntil > this.now) {
      return 'snoozed';
    }
    const limit = toHours(this.rulesFor(person).alertAfter) * HOUR;
    const silent = this.now.getTime() - this.since(person).getTime();
    if (person.alerted || silent >= limit) {
      return 'overdue';
    }
    // The alert isn't due yet, but only a real upload shows that backup works
    if (!person.lastUpload) {
      return this.phoneSignedIn(person) ? 'waiting' : 'noPhone';
    }
    return silent >= limit * 0.7 ? 'quiet' : 'ok';
  }

  /** Quietest first, with signed-out devices at the end */
  quietestFirst(devices: Device[]): Device[] {
    return [...devices].sort((a, b) => Number(a.gone) - Number(b.gone) || a.lastSeen.getTime() - b.lastSeen.getTime());
  }

  devicesOf(person: User): Device[] {
    return this.quietestFirst(this.devices.filter(({ userId }) => userId === person.id));
  }

  deviceName(device: Device): string {
    return device.nickname || device.model;
  }

  /** A phone counts as quiet once it is silent for as long as that person's alert takes */
  deviceStatus(device: Device): DeviceStatusKey {
    if (device.gone) {
      return 'gone';
    }
    if (device.kind === 'browser') {
      return 'browser';
    }
    const person = this.users.find(({ id }) => id === device.userId);
    const limit = toHours((person ? this.rulesFor(person) : this.rules).alertAfter) * HOUR;
    return this.now.getTime() - device.lastSeen.getTime() >= limit ? 'quiet' : 'connected';
  }

  /** The latest contact from any of their phones, null when no phone app has ever signed in */
  appLastSeen(person: User): Date | null {
    const seen = this.devices.filter(({ userId, kind }) => userId === person.id && kind === 'phone').map(({ lastSeen }) => lastSeen.getTime());
    return seen.length > 0 ? new Date(Math.max(...seen)) : null;
  }

  /** Why uploads may have stopped, judged from when the app last made contact */
  hint(person: User): string {
    const lastSeen = this.appLastSeen(person);
    if (!lastSeen) {
      return 'No phone app has ever signed in for this person.';
    }
    const silent = this.now.getTime() - lastSeen.getTime();
    return silent < 2 * DAY
      ? 'Their app is in contact with Immich, so either they took no photos, or backup is off, lost its permission, or is waiting for Wi-Fi or a charger.'
      : 'Their app has gone silent too. The phone may be off, signed out, or not running the app.';
  }

  /** The address a person's channel sends to, or empty when it's off */
  address(person: User, channel: Channel): string {
    const entry = person.reach[channel.id];
    if (!entry?.on) {
      return '';
    }
    return entry.address || (entry.saved ? 'their saved address' : channel.type === 'email' ? person.email : '');
  }

  /** Their own channels that are switched on and verified. Without one, their alerts go to the admin. */
  reachable(person: User): Channel[] {
    return this.channels.filter(
      (channel) => channel.enabled && channelDefs[channel.type].user && person.reach[channel.id]?.verified && this.address(person, channel),
    );
  }

  /** Watched, but nothing of their own is verified: their alerts come to the admin */
  adminOnly(person: User): boolean {
    return person.watch && this.reachable(person).length === 0;
  }

  /** Switched-on channels that reach the admin */
  get adminChannels(): Channel[] {
    return this.channels.filter((channel) => channel.enabled && channel.adminOn && hasAdminAddress(channel));
  }

  /** One line on what the admin will hear, and how */
  get adminSummary(): string {
    const { when, ignoredAfter, quietPhones, summary } = this.admin;
    if (this.adminChannels.length === 0) {
      return 'No channel can reach you yet.';
    }
    const about = [
      when === 'all' && 'every alert',
      when !== 'all' && 'alerts for people with no channel of their own',
      when === 'ignored' && `anyone who ignores ${ignoredAfter} ${ignoredAfter === 1 ? 'reminder' : 'reminders'}`,
      quietPhones && 'quiet phones',
      summary && 'the week in a summary',
    ].filter(Boolean);
    return `You're told about ${about.join(', ').replace(/, ([^,]*)$/, ' and $1')}, by ${this.adminChannels.map(({ name }) => name).join(' and ')}.`;
  }

  /** What the weekly summary would say right now. The server writes the real one, in summary() in sender.py. */
  get weeklySummary(): Message {
    const watched = this.users.filter(({ watch }) => watch);
    const order: StatusKey[] = ['overdue', 'noPhone', 'waiting', 'snoozed'];
    const rest = watched
      .map((person) => ({ person, status: this.status(person) }))
      .filter(({ status }) => order.includes(status))
      .sort((a, b) => order.indexOf(a.status) - order.indexOf(b.status) || this.since(a.person).getTime() - this.since(b.person).getTime());
    const text = ({ person, status }: { person: User; status: StatusKey }) => {
      if (status === 'snoozed') {
        return `snoozed until ${messageDate(person.snoozedUntil!, this.timeZone)}`;
      }
      if (status !== 'overdue') {
        return status === 'noPhone' ? 'no phone signed in' : 'waiting for the first upload';
      }
      const days = Math.max(0, daysBetween(this.since(person), this.now));
      return `no uploads for ${days} ${days === 1 ? 'day' : 'days'}`;
    };
    const nothing = watched.length > 0 ? 'Everyone you watch is backing up. Nothing to do.' : 'Nobody is being watched. Switch people on under Users.';
    const body = rest.length > 0 ? rest.map((row) => `${row.person.name}: ${text(row)}`) : [nothing];
    if (this.server?.problem) {
      body.unshift(`${this.server.problem}, so this may be out of date.`);
    }
    return { subject: `immissing this week: ${watched.length - rest.length} of ${watched.length} backing up`, body: body.join('\n') };
  }

  next(person: User): string {
    const status = this.status(person);
    const rules = this.rulesFor(person);
    if (status === 'off') {
      return 'Not watched, so nothing will be sent.';
    }
    if (status === 'snoozed') {
      return `Snoozed until ${shortDate(person.snoozedUntil!)}. Nothing is sent before then.`;
    }
    if (status !== 'overdue') {
      return `First alert ${shortDate(this.alertDue(person))} if nothing new arrives.`;
    }
    if (person.backSince) {
      const due = new Date(person.backSince.getTime() + toHours(rules.backAfter) * HOUR);
      return `Their phone is connected, waiting for the first upload. If nothing arrives by ${shortDate(due)}, a follow-up goes out.`;
    }
    if (rules.maxRepeats > 0 && person.remindersSent >= rules.maxRepeats) {
      return 'All reminders sent. Quiet until uploads start again.';
    }
    const count = rules.maxRepeats > 0 ? ` ${person.remindersSent + 1} of ${rules.maxRepeats}` : '';
    return `Reminder${count} goes out within ${inWords(rules.repeatEvery)} if nothing new arrives.`;
  }

  values(person: User, audience: Audience): Record<string, string> {
    const lastSeen = this.appLastSeen(person);
    const user = audience === 'user';
    const early = person.quietSince && person.quietSince < person.watchedSince ? person.quietSince : null;
    const byPhone = this.devices.some((d) => d.userId === person.id && d.kind === 'phone' && d.lastSeen.getTime() === early?.getTime());
    let since = `we started watching on ${messageDate(person.watchedSince, this.timeZone)}`;
    if (person.lastUpload) {
      since = messageDate(person.lastUpload, this.timeZone);
    } else if (early) {
      const how = byPhone ? (user ? 'your phone last reached Immich' : 'their phone last reached Immich') : user ? 'you last used Immich' : 'they last used Immich';
      since = `${messageDate(early, this.timeZone)}, when ${how}`;
    }
    const helper = this.contact;
    const address = this.immichUrl ? `enter the server address ${this.immichUrl}, and ` : '';
    const phoneNote = this.phoneSignedIn(person)
      ? ''
      : user
        ? `No phone of yours is signed in to Immich, so nothing can back up. To set it up, install the Immich app, ${address}sign in with ${person.email}, then turn on backup. Forgot your password? Ask ${helper.text} to reset it. `
        : 'No phone of theirs is signed in to Immich. ';
    return {
      name: user ? person.name.split(' ')[0] : person.name,
      last_upload: since,
      phone_note: phoneNote,
      email: person.email,
      admin_name: helper.name || 'your Immich admin',
      admin_email: helper.email,
      admin_contact: helper.text,
      days: String(daysBetween(this.since(person), this.now)),
      app_last_seen: lastSeen ? messageDate(lastSeen, this.timeZone) : 'never',
      immich_url: this.immichUrl,
      repeat_number: String(Math.max(1, person.remindersSent)),
      help_url: this.helpUrl || defaultHelpUrl,
    };
  }

  message(channelId: string | undefined, audience: Audience, kind: MessageKind): Message {
    const set = (channelId && this.channelMessages[channelId]) || this.messages;
    return set[audience][kind];
  }

  log(partial: Omit<HistoryEntry, 'id' | 'at'>) {
    if (!demo) {
      return;
    }
    this.history.unshift(entry({ at: new Date(), ...partial }));
  }

  removeChannel(id: string) {
    this.channels = this.channels.filter((channel) => channel.id !== id);
    delete this.channelMessages[id];
    for (const person of this.users) {
      delete person.reach[id];
    }
  }
}

export const store = new Store();
