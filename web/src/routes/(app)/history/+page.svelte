<script lang="ts">
  import { page } from '$app/state';
  import HistoryList from '#lib/components/HistoryList.svelte';
  import PageHeader from '#lib/components/PageHeader.svelte';
  import { groupHistory, groupStatus } from '#lib/history.ts';
  import { demo, store } from '#lib/store.svelte.ts';
  import { ButtonGroup, Select, Text } from '@immich/ui';

  let show = $state<'all' | 'failed'>('all');
  let personId = $state(page.url.searchParams.get('person') ?? '');

  const groups = $derived(
    groupHistory(store.history, store.users).filter(
      (group) => (show === 'all' || groupStatus(group) === 'failed') && (!personId || group.personId === personId),
    ),
  );
  const people = $derived([{ value: '', label: 'Everyone' }, ...store.users.map(({ id, name }) => ({ value: id, label: name }))]);
</script>

<PageHeader
  title="History"
  description="Every message, who it went to, and whether it got through."
/>

<div class="mb-4 flex flex-wrap items-center gap-3">
  <ButtonGroup size="small" aria-label="Show" items={[{ value: 'all', label: 'All' }, { value: 'failed', label: 'Failed' }]} bind:value={show} />
  <div class="w-56" role="group" aria-label="About"><Select options={people} bind:value={personId} /></div>
</div>

{#if groups.length === 0}
  <Text color="muted" class="rounded-2xl border border-dashed p-10 text-center">{show === 'failed' ? 'Nothing has failed.' : 'Nothing sent yet.'}</Text>
{:else}
  <HistoryList {groups} />
{/if}
