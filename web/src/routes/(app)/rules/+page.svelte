<script lang="ts">
  import PageHeader from '#lib/components/PageHeader.svelte';
  import Panel from '#lib/components/Panel.svelte';
  import RulesForm from '#lib/components/RulesForm.svelte';
  import { store } from '#lib/store.svelte.ts';
  import { Link, Text } from '@immich/ui';

  const custom = $derived(store.users.filter(({ rules }) => rules));
</script>

<PageHeader title="Alert rules" description="These apply to everyone who doesn't have their own. Changes save as you make them." />

<Panel title="Server defaults">
  <RulesForm bind:rules={store.rules} />
</Panel>

{#if custom.length > 0}
  <Text size="small" color="muted" class="mt-4">
    With their own rules:
    {#each custom as person, i (person.id)}{i > 0 ? ', ' : ''}<Link href="/users/{person.id}">{person.name}</Link>{/each}
  </Text>
{/if}
