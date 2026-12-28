import type { MessageKind, MessageSet } from './types.ts';

export const placeholders: { key: string; help: string }[] = [
  { key: 'name', help: "The person's name" },
  { key: 'email', help: 'The email they sign in to Immich with' },
  { key: 'last_upload', help: 'Date of the last upload, or when watching started' },
  { key: 'days', help: 'Days since then' },
  { key: 'app_last_seen', help: "When the phone's Immich app last made contact" },
  { key: 'immich_url', help: 'Your Immich address' },
  { key: 'repeat_number', help: 'Which reminder this is' },
  { key: 'help_url', help: 'Your page of phone tips (set it below)' },
  { key: 'phone_note', help: 'Setup steps when no phone of theirs is signed in, otherwise nothing' },
  { key: 'admin_contact', help: 'Who to ask for help: name and email (set it below)' },
  { key: 'admin_name', help: 'Who to ask for help: name' },
  { key: 'admin_email', help: 'Who to ask for help: email' },
];

/** Where {help_url} points until the admin chooses another page */
export const defaultHelpUrl = 'https://docs.immich.app/features/mobile-backup';

export const kinds: { key: MessageKind; label: string; help: string }[] = [
  { key: 'alert', label: 'Alert', help: 'The first message' },
  { key: 'reminder', label: 'Reminder', help: 'Each repeat after that' },
  { key: 'connected', label: 'Connected', help: 'After an alert, when their phone is in contact again. Skipped if a photo arrives within half an hour' },
  { key: 'noPhotos', label: 'No photos yet', help: 'When their phone is connected but nothing arrives. The wait is "Follow up after reconnecting" in Alert rules' },
  { key: 'allClear', label: 'All clear', help: 'When uploads start again' },
];

export const defaultMessages = (): MessageSet => ({
  user: {
    alert: {
      subject: 'immissing your photos, {name}',
      body: "Hi {name}, no new photos from your phone have reached Immich since {last_upload}. {phone_note}If you've taken any since then, open the Immich app and check that backup is on. Tips for your phone: {help_url} Need a hand? Ask {admin_contact}.",
    },
    reminder: {
      subject: 'Still immissing your photos, {name}',
      body: "Hi {name}, it's been {days} days since your last photo reached Immich. {phone_note}Open the Immich app and check that backup is on. Tips for your phone: {help_url} Need a hand? Ask {admin_contact}.",
    },
    connected: {
      subject: 'Your phone is connected, {name}',
      body: "Hi {name}, your phone is connected to Immich again, and we're waiting for its first new photo. Tap the cloud icon at the top of the Immich app and make sure Enable Backup is on. Backup may also need Wi-Fi or a charger, so it can take a day or two. To help it along, leave the Immich app open on Wi-Fi with the phone plugged in. Need a hand? Ask {admin_contact}.",
    },
    noPhotos: {
      subject: 'Your phone is connected, {name}, but no photos yet',
      body: "Hi {name}, your phone is connected to Immich, but no new photos have arrived yet. If you've taken any, the usual cause is the main backup switch. Open the Immich app, tap the cloud icon at the top and make sure Enable Backup is on. The other backup settings do nothing until it is. If it's already on, backup may be waiting for Wi-Fi or a charger, so try leaving the app open on Wi-Fi with the phone plugged in. If you haven't taken any, there's nothing to do. Tips for your phone: {help_url} Need a hand? Ask {admin_contact}.",
    },
    allClear: {
      subject: 'Your photos are back, {name}',
      body: "Hi {name}, you're connected to Immich and at least one new photo has been backed up. Nothing else to do.",
    },
  },
  admin: {
    alert: {
      subject: '{name}: no uploads for {days} days',
      body: '{name} has had no new uploads since {last_upload}. {phone_note}Their Immich app last made contact: {app_last_seen}.',
    },
    reminder: {
      subject: '{name}: still no uploads, reminder {repeat_number}',
      body: '{name} has now gone {days} days without an upload. {phone_note}Their Immich app last made contact: {app_last_seen}.',
    },
    connected: {
      subject: '{name}: phone connected, waiting for the first upload',
      body: "{name}'s phone is in contact with Immich again. No new uploads since {last_upload}.",
    },
    noPhotos: {
      subject: '{name}: phone connected, but no photos',
      body: "{name}'s phone is in contact with Immich (last on {app_last_seen}), but there are no new uploads since {last_upload}. Check Enable Backup in their app first: it's easy to miss, and the other backup settings do nothing without it. Otherwise they took no photos, or backup lost its permission or is waiting for Wi-Fi or a charger.",
    },
    allClear: {
      subject: '{name}: uploads are back',
      body: '{name} is connected to Immich and at least one new photo has been backed up.',
    },
  },
});

/** Saved wording, with the default for any message added since it was saved */
export const withDefaults = (saved: MessageSet): MessageSet => {
  const base = defaultMessages();
  return { user: { ...base.user, ...saved.user }, admin: { ...base.admin, ...saved.admin } };
};

const known = new Set(placeholders.map(({ key }) => key));

/** Placeholders in the text that immissing can't fill in */
export const unknownPlaceholders = (...texts: string[]): string[] => {
  const found = texts.flatMap((text) => [...text.matchAll(/\{([^{}]*)\}/g)].map((match) => match[1]));
  return [...new Set(found.filter((key) => !known.has(key)))];
};

export const fill = (text: string, values: Record<string, string>) =>
  text.replaceAll(/\{([^{}]*)\}/g, (whole, key: string) => values[key] ?? whole);
