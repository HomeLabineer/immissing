<script lang="ts">
  import DeviceList from '#lib/components/DeviceList.svelte';
  import PageHeader from '#lib/components/PageHeader.svelte';
  import { store } from '#lib/store.svelte.ts';
  import { ButtonGroup, Text } from '@immich/ui';

  let show = $state<'phones' | 'all'>('phones');
  const phones = $derived(store.devices.filter(({ kind }) => kind === 'phone'));
  const current = $derived(phones.filter(({ gone }) => !gone).length);
  const quiet = $derived(phones.filter((device) => store.deviceStatus(device) === 'quiet').length);
  const devices = $derived(store.quietestFirst(show === 'phones' ? phones : store.devices));
</script>

<PageHeader title="Devices" description="{current} {current === 1 ? 'phone' : 'phones'} · {quiet === 0 ? 'none' : quiet} quiet">
  {#snippet actions()}
    <ButtonGroup size="small" aria-label="Show" items={[{ value: 'phones', label: 'Phones' }, { value: 'all', label: 'Phones and browsers' }]} bind:value={show} />
  {/snippet}
</PageHeader>

<Text size="small" class="mb-4">
  Quietest first. This is when each device last connected to Immich, not when it last uploaded. Immich doesn't say which device a photo came from.
</Text>

{#if devices.length === 0}
  <Text color="muted" class="rounded-2xl border border-dashed p-10 text-center">No devices have signed in yet.</Text>
{:else}
  <DeviceList {devices} showPerson />
{/if}
