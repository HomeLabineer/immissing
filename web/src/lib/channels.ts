import {
  mdiApi,
  mdiBellOutline,
  mdiBellRingOutline,
  mdiCellphoneMessage,
  mdiChatOutline,
  mdiDotsHorizontalCircleOutline,
  mdiEmailOutline,
  mdiMatrix,
  mdiMessageTextOutline,
  mdiPound,
} from '@mdi/js';
import type { ChannelType } from './types.ts';

export type FieldDef = {
  key: string;
  label: string;
  placeholder?: string;
  description?: string;
  secret?: boolean;
  optional?: boolean;
  options?: { value: string; label: string }[];
  initial?: string;
};

export type ChannelDef = {
  label: string;
  icon: string;
  summary: string;
  fields: FieldDef[];
  /** How to reach the admin. Missing when the fields above already say it. */
  admin?: FieldDef;
  /** How to reach one person. Missing when this channel can only go to the admin. */
  user?: FieldDef;
};

export const channelDefs: Record<ChannelType, ChannelDef> = {
  email: {
    label: 'Email',
    icon: mdiEmailOutline,
    summary: "Uses each person's Immich address",
    fields: [
      { key: 'host', label: 'Mail server', placeholder: 'smtp.example.com' },
      { key: 'port', label: 'Port', placeholder: '587', initial: '587' },
      {
        key: 'security',
        label: 'Security',
        initial: 'starttls',
        options: [
          { value: 'starttls', label: 'STARTTLS (587)' },
          { value: 'tls', label: 'TLS (465)' },
          { value: 'none', label: 'None (25)' },
        ],
      },
      { key: 'username', label: 'Username', optional: true },
      { key: 'password', label: 'Password', secret: true, optional: true },
      { key: 'from', label: 'From address', placeholder: 'immissing <photos@example.com>' },
    ],
    admin: { key: 'admin', label: 'Send admin alerts to', description: 'Your email address.', placeholder: 'admin@example.com' },
    user: { key: 'user', label: 'Email address', description: 'Filled in from Immich. Type another address to use that instead.' },
  },
  ntfy: {
    label: 'ntfy',
    icon: mdiBellRingOutline,
    summary: 'Push messages to a topic',
    fields: [
      { key: 'server', label: 'Server', initial: 'https://ntfy.sh' },
      { key: 'token', label: 'Access token', secret: true, optional: true },
    ],
    admin: { key: 'admin', label: 'Send admin alerts to', description: 'A topic you subscribe to.', placeholder: 'immissing-admin' },
    user: { key: 'user', label: 'Topic', placeholder: 'their-own-topic' },
  },
  gotify: {
    label: 'Gotify',
    icon: mdiBellOutline,
    summary: 'Self-hosted push messages',
    fields: [{ key: 'server', label: 'Server', placeholder: 'https://gotify.example.com' }],
    admin: { key: 'admin', label: 'Send admin alerts to', description: 'The token of a Gotify app you get messages from.', secret: true },
    user: { key: 'user', label: 'App token', secret: true },
  },
  pushover: {
    label: 'Pushover',
    icon: mdiCellphoneMessage,
    summary: 'Push messages to phones',
    fields: [{ key: 'token', label: 'Application token', secret: true }],
    admin: { key: 'admin', label: 'Send admin alerts to', description: 'Your Pushover user key.', secret: true },
    user: { key: 'user', label: 'User key', secret: true },
  },
  telegram: {
    label: 'Telegram',
    icon: mdiChatOutline,
    summary: 'Messages from your own bot',
    fields: [{ key: 'token', label: 'Bot token', secret: true }],
    admin: { key: 'admin', label: 'Send admin alerts to', description: 'Your Telegram chat ID. Message your bot once first.', placeholder: '123456789' },
    user: { key: 'user', label: 'Chat ID', placeholder: '123456789', description: 'They have to message your bot once first.' },
  },
  discord: {
    label: 'Discord',
    icon: mdiMessageTextOutline,
    summary: 'Posts to a channel through a webhook',
    fields: [],
    admin: { key: 'admin', label: 'Send admin alerts to', description: 'The webhook of a channel you read.', placeholder: 'https://discord.com/api/webhooks/…', secret: true },
    user: { key: 'user', label: 'Channel webhook', secret: true, description: 'Discord webhooks post to a channel, so use one this person reads.' },
  },
  slack: {
    label: 'Slack',
    icon: mdiPound,
    summary: 'Posts to a channel through a webhook',
    fields: [],
    admin: { key: 'admin', label: 'Send admin alerts to', description: 'The webhook of a channel you read.', placeholder: 'https://hooks.slack.com/services/…', secret: true },
    user: { key: 'user', label: 'Channel webhook', secret: true },
  },
  matrix: {
    label: 'Matrix',
    icon: mdiMatrix,
    summary: 'Messages to a room',
    fields: [
      { key: 'server', label: 'Homeserver', placeholder: 'https://matrix.example.com' },
      { key: 'token', label: 'Access token', secret: true },
    ],
    admin: { key: 'admin', label: 'Send admin alerts to', description: 'A room you read.', placeholder: '!room:example.com' },
    user: { key: 'user', label: 'Room', placeholder: '!room:example.com' },
  },
  webhook: {
    label: 'Webhook',
    icon: mdiApi,
    summary: 'Sends JSON to any address. Admin only',
    fields: [{ key: 'secret', label: 'Authorization header', secret: true, optional: true }],
    admin: { key: 'admin', label: 'Send admin alerts to', description: 'The address that receives the JSON.', placeholder: 'https://example.com/hook' },
  },
  other: {
    label: 'Other',
    icon: mdiDotsHorizontalCircleOutline,
    summary: 'Any service Apprise supports',
    fields: [],
    admin: { key: 'admin', label: 'Send admin alerts to', description: 'Your Apprise address.', placeholder: 'service://…', secret: true },
    user: { key: 'user', label: 'Apprise address', placeholder: 'service://…', secret: true },
  },
};

export const channelTypes = Object.keys(channelDefs) as ChannelType[];
