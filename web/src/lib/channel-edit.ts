import { channelDefs } from './channels.ts';
import type { Channel, ChannelType } from './types.ts';

/**
 * A random id. crypto.randomUUID only exists on https and localhost, and the panel
 * is often opened over plain http on a home network. getRandomValues works everywhere.
 */
const randomId = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, '0')).join('');

export const newChannel = (type: ChannelType): Channel => ({
  id: randomId(),
  type,
  name: channelDefs[type].label,
  enabled: true,
  config: Object.fromEntries(channelDefs[type].fields.map(({ key, initial }) => [key, initial ?? ''])),
  adminAddress: '',
  adminOn: true,
  lastTest: null,
});

/** Labels of the required fields that are still empty */
export const missingFields = (channel: Channel): string[] => {
  const def = channelDefs[channel.type];
  const saved = (key: string) => channel.saved?.includes(key) ?? false;
  const missing = def.fields.filter(({ key, optional }) => !optional && !channel.config[key]?.trim() && !saved(key)).map(({ label }) => label);
  // The admin address is needed only where the channel can't message anyone else
  if (def.admin && !def.user && !channel.adminAddress.trim() && !saved('admin')) {
    missing.push('Where admin alerts go');
  }
  return channel.name.trim() ? missing : ['Name', ...missing];
};
