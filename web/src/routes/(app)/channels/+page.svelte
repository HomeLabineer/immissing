<script lang="ts">
  import ChannelModal from '#lib/components/ChannelModal.svelte';
  import PageHeader from '#lib/components/PageHeader.svelte';
  import { channelDefs } from '#lib/channels.ts';
  import { timeAgo } from '#lib/format.ts';
  import { demo, hasAdminAddress, store } from '#lib/store.svelte.ts';
  import type { Channel } from '#lib/types.ts';
  import { Button, Icon, IconButton, modalManager, Switch, Text, toastManager } from '@immich/ui';
  import { mdiAlertCircleOutline, mdiCheckCircleOutline, mdiPlus, mdiTrashCanOutline } from '@mdi/js';

  const reach = (channel: Channel) => {
    const people = channelDefs[channel.type].user ? store.users.filter((person) => person.watch && store.reachable(person).some(({ id }) => id === channel.id)).length : 0;
    const parts = [];
    if (people > 0) {
      parts.push(`${people} ${people === 1 ? 'person' : 'people'}`);
    }
    if (hasAdminAddress(channel) && channel.adminOn) {
      parts.push('you');
    }
    return parts.length > 0 ? `Reaches ${parts.join(' and ')}` : 'Reaches nobody yet';
  };

  const add = async () => {
    const channel = await modalManager.show(ChannelModal, {});
    if (channel) {
      store.channels.push(channel);
      toastManager.success({ title: `${channel.name} added`, description: 'Send a test to check it works.' });
    }
  };

  const edit = async (channel: Channel) => {
    const updated = await modalManager.show(ChannelModal, { channel });
    if (updated) {
      store.channels[store.channels.findIndex(({ id }) => id === updated.id)] = { ...updated, lastTest: null };
      toastManager.success({ title: `${updated.name} saved`, description: 'Send a test to check it still works.' });
    }
  };

  const test = async (channel: Channel) => {
    if (demo) {
      channel.lastTest = { ok: true, at: new Date() };
      store.log({ kind: 'test', about: 'Test message', to: 'Admin', channel: channel.name, ok: true });
      toastManager.success({ title: 'Test sent (preview only)', description: channel.name });
      return;
    }
    testing = channel.id;
    try {
      const [result] = await store.test(`/api/channels/${encodeURIComponent(channel.id)}/test`);
      if (result.ok) {
        toastManager.success({ title: 'Test sent', description: `Check your inbox for a message from ${channel.name}.` });
      } else {
        toastManager.danger({ title: `${channel.name} didn't send`, description: result.error });
      }
    } catch (error) {
      toastManager.danger({ title: "Couldn't send a test", description: error instanceof Error ? error.message : String(error) });
    } finally {
      testing = '';
    }
  };

  let testing = $state('');

  const remove = async (channel: Channel) => {
    const confirmed = await modalManager.showDialog({
      title: `Remove ${channel.name}?`,
      icon: false,
      prompt: "Its settings, its wording and everyone's address for it are deleted too.",
      confirmText: 'Remove',
    });
    if (confirmed) {
      store.removeChannel(channel.id);
    }
  };
</script>

<PageHeader title="Channels" description="The ways immissing can send a message.">
  {#snippet actions()}
    <Button size="small" shape="round" leadingIcon={mdiPlus} onclick={add}>Add channel</Button>
  {/snippet}
</PageHeader>

{#if store.channels.length === 0}
  <div class="flex flex-col items-center gap-3 rounded-2xl border border-dashed p-10 text-center">
    <Text>No channels yet, so nothing can be sent.</Text>
    <Button size="small" shape="round" leadingIcon={mdiPlus} onclick={add}>Add channel</Button>
  </div>
{:else}
  <ul class="flex flex-col gap-3">
    {#each store.channels as channel (channel.id)}
      <li class="grid grid-cols-[auto_1fr] items-center gap-x-4 gap-y-3 rounded-2xl border p-4 sm:flex sm:flex-wrap">
        <Icon icon={channelDefs[channel.type].icon} size="1.75rem" class={channel.enabled ? 'text-primary' : 'text-gray-500'} aria-hidden />
        <div class="min-w-0 grow sm:min-w-40">
          <p class="font-medium">{channel.name}</p>
          <Text size="small" color="muted">{channel.enabled ? reach(channel) : 'Off'}</Text>
          {#if channel.lastTest}
            <p class="mt-1 flex items-center gap-1 text-sm {channel.lastTest.ok ? 'text-gray-600 dark:text-gray-400' : 'text-danger'}">
              <Icon icon={channel.lastTest.ok ? mdiCheckCircleOutline : mdiAlertCircleOutline} size="1rem" aria-hidden />
              Test {channel.lastTest.ok ? 'worked' : 'failed'} {timeAgo(channel.lastTest.at, new Date())}
            </p>
          {:else}
            <Text size="small" color="warning">Not tested yet</Text>
          {/if}
        </div>
        <div class="col-start-2 -ms-3 flex items-center gap-1 sm:ms-0">
          <Button
            size="small"
            shape="round"
            variant="ghost"
            disabled={!hasAdminAddress(channel) || testing === channel.id}
            loading={testing === channel.id}
            title={hasAdminAddress(channel) ? undefined : 'Add an admin address to send a test'}
            onclick={() => test(channel)}>Test</Button
          >
          <Button size="small" shape="round" variant="ghost" onclick={() => edit(channel)}>Edit</Button>
          <IconButton icon={mdiTrashCanOutline} size="small" shape="round" variant="ghost" color="secondary" aria-label="Remove {channel.name}" onclick={() => remove(channel)} />
          <Switch bind:checked={channel.enabled} aria-label="Use {channel.name}" class="ms-2" />
        </div>
      </li>
    {/each}
  </ul>
{/if}
