<script lang="ts">
  import { channelDefs, channelTypes } from '#lib/channels.ts';
  import ChannelFields from '#lib/components/ChannelFields.svelte';
  import { missingFields, newChannel } from '#lib/channel-edit.ts';
  import type { Channel, ChannelType } from '#lib/types.ts';
  import { Button, HStack, Icon, Modal, ModalBody, ModalFooter, Text } from '@immich/ui';

  type Props = { channel?: Channel; onClose: (channel?: Channel) => void };
  let { channel, onClose }: Props = $props();

  // The dialog edits its own copy, so closing it throws changes away
  // svelte-ignore state_referenced_locally
  const isNew = !channel;
  // svelte-ignore state_referenced_locally
  let draft = $state<Channel | undefined>(channel && $state.snapshot(channel));
  const missing = $derived(draft ? missingFields(draft) : []);

  const choose = (type: ChannelType) => (draft = newChannel(type));
</script>

<Modal
  title={draft ? `${isNew ? 'Add' : 'Edit'} ${channelDefs[draft.type].label}` : 'Add a channel'}
  icon={draft ? channelDefs[draft.type].icon : false}
  size={draft ? 'small' : 'medium'}
  onClose={() => onClose()}
>
  <ModalBody>
    {#if draft}
      <div class="flex flex-col gap-4">
        <ChannelFields bind:channel={draft} />
        {#if channelDefs[draft.type].user && draft.type !== 'email'}
          <Text size="small" color="muted">To message people here too, add their address on their own page under Users.</Text>
        {/if}
      </div>
    {:else}
      <div class="grid gap-2 sm:grid-cols-2">
        {#each channelTypes as type (type)}
          <button
            type="button"
            class="hover:bg-subtle focus-visible:outline-primary flex items-center gap-3 rounded-xl border p-3 text-start focus-visible:outline-2 dark:hover:bg-white/5"
            onclick={() => choose(type)}
          >
            <Icon icon={channelDefs[type].icon} size="1.5rem" class="text-primary shrink-0" aria-hidden />
            <span>
              <span class="block font-medium">{channelDefs[type].label}</span>
              <span class="block text-sm text-gray-600 dark:text-gray-400">{channelDefs[type].summary}</span>
            </span>
          </button>
        {/each}
      </div>
    {/if}
  </ModalBody>
  <!-- Keep the footer mounted: @immich/ui 0.96 crashes if it disappears while the dialog is open -->
  <ModalFooter>
    {#if draft}
      <div class="flex w-full flex-col gap-2">
        {#if missing.length > 0}<Text size="small" color="muted">Still needed: {missing.join(', ')}</Text>{/if}
        <HStack fullWidth>
          <Button shape="round" color="secondary" fullWidth onclick={() => (isNew ? (draft = undefined) : onClose())}>{isNew ? 'Back' : 'Cancel'}</Button>
          <Button shape="round" fullWidth disabled={missing.length > 0} onclick={() => onClose($state.snapshot(draft))}>Save</Button>
        </HStack>
      </div>
    {:else}
      <Button shape="round" color="secondary" fullWidth onclick={() => onClose()}>Cancel</Button>
    {/if}
  </ModalFooter>
</Modal>
