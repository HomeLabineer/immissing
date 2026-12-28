<script lang="ts">
  import { links, version } from '#lib/about.ts';
  import { api } from '#lib/api.ts';
  import Panel from '#lib/components/Panel.svelte';
  import { demo, store } from '#lib/store.svelte.ts';
  import type { UpdateCheck } from '#lib/types.ts';
  import { Button, Field, Link, Switch, Text } from '@immich/ui';

  // The preview pretends the next version is out
  const demoAnswer: UpdateCheck = { latest: version.replace(/^(\d+)\.(\d+)\..*/, (_, a, b) => `${a}.${Number(b) + 1}.0`), newer: true };

  let answer = $state<UpdateCheck | null>(null);
  let failed = $state('');
  let asking = $state(false);
  const found = $derived(answer ?? store.server?.update ?? null);

  const check = async () => {
    asking = true;
    failed = '';
    try {
      answer = demo ? demoAnswer : await api.post<UpdateCheck>('/api/updates/check');
      if (store.server) {
        store.server.update = answer;
      }
    } catch (error) {
      failed = error instanceof Error ? error.message : String(error);
    } finally {
      asking = false;
    }
  };
</script>

<Panel title="Updates">
  <div class="flex flex-wrap items-center justify-between gap-3" aria-live="polite">
    <div>
      {#if failed}
        <Text color="danger">{failed}</Text>
      {:else if found?.newer}
        <p class="font-medium">immissing {found.latest} is available</p>
        <Text size="small" color="muted">
          You have {store.server?.version ?? version}. <Link href={`${links.source}/releases/tag/v${found.latest}`} target="_blank" rel="noreferrer">See what's new</Link>, then pull the new image to update.
        </Text>
      {:else if found}
        <p>You have the latest version, {store.server?.version ?? version}.</p>
      {:else}
        <p>You have immissing {store.server?.version ?? version}.</p>
      {/if}
    </div>
    <Button size="small" shape="round" variant="outline" loading={asking} disabled={asking} onclick={check}>Check now</Button>
  </div>
  <Field label="Check once a day" description={store.adminChannels.length > 0
      ? 'You get one message about each new version, where your admin alerts go.'
      : "No channel can reach you yet, so you'd only see new versions here."}>
    <Switch bind:checked={store.updateCheck} />
  </Field>
  <Text size="small" color="muted">
    Checking asks GitHub for the latest version number. It sends nothing about you, your server or the people on it, and nothing is installed. With this off, immissing never contacts GitHub unless you click Check now.
  </Text>
</Panel>
