<script lang="ts">
  import { channelDefs } from '#lib/channels.ts';
  import PageHeader from '#lib/components/PageHeader.svelte';
  import Panel from '#lib/components/Panel.svelte';
  import { demo, store } from '#lib/store.svelte.ts';
  import type { AdminAlerts, Channel } from '#lib/types.ts';
  import { Alert, Button, Field, Input, Label, Link, NumberInput, PasswordInput, Select, Switch, Text, toastManager } from '@immich/ui';

  const options: { value: AdminAlerts; label: string }[] = [
    { value: 'all', label: 'Every time someone gets an alert' },
    { value: 'ignored', label: 'Only when reminders are ignored' },
    { value: 'never', label: 'Never' },
  ];

  const wantsAny = $derived(store.admin.when !== 'never' || store.admin.quietPhones || store.admin.problems);

  let testing = $state(false);

  const test = async (channels: Channel[]) => {
    if (demo) {
      for (const channel of channels) {
        channel.lastTest = { ok: true, at: new Date() };
        store.log({ kind: 'test', about: 'Test message', to: 'Admin', channel: channel.name, ok: true });
      }
      toastManager.success({ title: 'Test sent (preview only)', description: channels.map(({ name }) => name).join(', ') });
      return;
    }
    testing = true;
    try {
      const results = await store.test('/api/admin/test');
      const failed = results.filter(({ ok }) => !ok);
      if (failed.length === 0) {
        toastManager.success({ title: 'Test sent', description: results.map(({ channel }) => channel).join(', ') });
      } else {
        toastManager.danger({ title: `${failed.map(({ channel }) => channel).join(', ')} didn't send`, description: failed[0].error });
      }
    } catch (error) {
      toastManager.danger({ title: "Couldn't send a test", description: error instanceof Error ? error.message : String(error) });
    } finally {
      testing = false;
    }
  };
</script>

<PageHeader title="Admin alerts" description="What you hear about, and how. Nobody else gets these." />

<div class="flex flex-col gap-6">
  {#if wantsAny && store.adminChannels.length === 0}
    <Alert color="warning" size="small" title="No channel can reach you, so you won't hear about anything. Switch one on below." />
  {/if}

  <Panel title="What you hear about">
    <div class="flex flex-col gap-1">
      <Label label="Someone's photos stop arriving" size="small" />
      <div class="max-w-96" role="group" aria-label="Someone's photos stop arriving">
        <Select {options} bind:value={store.admin.when} />
      </div>
      <Text size="small" color="muted">For people with a verified channel of their own. Everyone else's alerts always come to you.</Text>
    </div>
    {#if store.admin.when === 'ignored'}
      <Field label="Ignored reminders before you're told">
        <NumberInput bind:value={store.admin.ignoredAfter} min={1} class="max-w-28" />
      </Field>
    {/if}
    {#if store.admin.when !== 'never'}
      <Field label="Uploads start again" description="An all clear for anyone you were told about.">
        <Switch bind:checked={store.admin.allClear} />
      </Field>
    {/if}
    <Field
      label="A phone goes quiet"
      description="One of a watched person's phones stops connecting to Immich, even if photos still arrive from another. You're told once per phone, after the same wait as that person's alert."
    >
      <Switch bind:checked={store.admin.quietPhones} />
    </Field>
    <Field label="immissing has a problem" description="Immich can't be reached, the API key stops working, or a message isn't delivered.">
      <Switch bind:checked={store.admin.problems} />
    </Field>
  </Panel>

  <Panel title="Where to reach you">
    {#if store.channels.length === 0}
      <Text>There are no channels yet. <Link href="/channels">Add one</Link></Text>
    {/if}
    {#each store.channels as channel (channel.id)}
      {const def = $derived(channelDefs[channel.type].admin)}
      {#if def}
        <div class="flex flex-col gap-3">
          <Field label={channel.name} description={channel.enabled ? undefined : 'This channel is switched off for everyone.'}>
            <Switch bind:checked={channel.adminOn} />
          </Field>
          {#if channel.adminOn}
            <Field label={def.label} description={def.description}>
              {#if def.secret}
                <PasswordInput bind:value={channel.adminAddress} autocomplete="off" placeholder={channel.saved?.includes('admin') ? 'Saved. Type to replace' : undefined} />
              {:else}
                <Input bind:value={channel.adminAddress} placeholder={def.placeholder} />
              {/if}
            </Field>
          {/if}
        </div>
      {/if}
    {/each}
    {#snippet footer()}
      <Button size="small" shape="round" variant="ghost" href="/messages?to=admin">Edit the wording</Button>
      <Button size="small" shape="round" variant="outline" disabled={store.adminChannels.length === 0 || testing} loading={testing} onclick={() => test(store.adminChannels)}>Send me a test</Button>
    {/snippet}
  </Panel>
</div>
