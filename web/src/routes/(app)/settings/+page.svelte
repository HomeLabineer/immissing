<script lang="ts">
  import { contactEmail, demoReport, links, version } from '#lib/about.ts';
  import ConnectionForm from '#lib/components/ConnectionForm.svelte';
  import DiagnosticsModal from '#lib/components/DiagnosticsModal.svelte';
  import PageHeader from '#lib/components/PageHeader.svelte';
  import Panel from '#lib/components/Panel.svelte';
  import UpdatesPanel from '#lib/components/UpdatesPanel.svelte';
  import { api } from '#lib/api.ts';
  import { demo, store } from '#lib/store.svelte.ts';
  import { Button, Field, Icon, Input, Link, modalManager, PasswordInput, Select, Text, toastManager } from '@immich/ui';
  import { mdiBugOutline, mdiCoffeeOutline, mdiEmailOutline, mdiGithub } from '@mdi/js';

  let url = $state(store.immichUrl);
  let apiKey = $state(demo ? 'made-up-key' : '');
  let checked = $state(false);
  let saving = $state(false);

  const message = (error: unknown) => (error instanceof Error ? error.message : String(error));

  const checkConnection = demo ? undefined : (url: string, apiKey: string) => api.post<{ ok: boolean; message: string }>('/api/immich/check', { url, apiKey });

  const saveConnection = async () => {
    if (demo) {
      store.immichUrl = url.trim().replace(/\/+$/, '');
      toastManager.success({ title: 'Connection saved' });
      return;
    }
    saving = true;
    try {
      store.apply(await api.put('/api/immich', { url: url.trim(), apiKey }));
      apiKey = '';
      checked = false;
      toastManager.success({ title: 'Connection saved', description: 'immissing checked Immich straight away.' });
    } catch (error) {
      toastManager.danger({ title: "Couldn't save the connection", description: message(error) });
    } finally {
      saving = false;
    }
  };

  let current = $state('');
  let next = $state('');
  let repeat = $state('');
  const mismatch = $derived(repeat.length > 0 && next !== repeat);

  const savePassword = async () => {
    if (demo) {
      current = next = repeat = '';
      toastManager.success({ title: 'Password changed (preview only)' });
      return;
    }
    try {
      await api.put('/api/password', { current, new: next });
      current = next = repeat = '';
      toastManager.success({ title: 'Password changed', description: 'Other browsers were signed out.' });
    } catch (error) {
      toastManager.danger({ title: "Couldn't change the password", description: message(error) });
    }
  };

  let reporting = $state(false);

  const diagnostics = async () => {
    reporting = true;
    try {
      const { report } = demo ? { report: demoReport } : await api.get<{ report: string }>('/api/diagnostics');
      await modalManager.show(DiagnosticsModal, { report, version: store.server?.version ?? version, immichVersion: store.server?.immichVersion ?? '' });
    } catch (error) {
      toastManager.danger({ title: "Couldn't make the report", description: message(error) });
    } finally {
      reporting = false;
    }
  };

  const about = [
    { icon: mdiGithub, label: 'Source code and docs', href: links.source, text: 'GitHub' },
    { icon: mdiBugOutline, label: 'Report a problem or suggest something', href: links.issues, text: 'GitHub issues' },
    { icon: mdiEmailOutline, label: 'Say hello, or report a security problem in private', href: `mailto:${contactEmail}`, text: contactEmail },
    { icon: mdiCoffeeOutline, label: 'Like it? Leave a tip. immissing is free either way', href: links.tip, text: 'Ko-fi' },
  ];
</script>

<PageHeader title="Settings" />

<div class="flex flex-col gap-6">
  <Panel title="Immich">
    <ConnectionForm
      bind:url
      bind:apiKey
      bind:checked
      keySaved={!demo && !!store.server?.connected}
      keyFromSecret={store.server?.keyFromSecret}
      onCheck={checkConnection}
    />
    {#if store.server?.immichVersion}
      <Text size="small" color="muted">Connected to Immich {store.server.immichVersion}.</Text>
    {/if}
    {#snippet footer()}
      <Button size="small" shape="round" disabled={!checked || saving} loading={saving} onclick={saveConnection}>Save</Button>
    {/snippet}
  </Panel>

  {#if !demo}
    <Panel
      title="Who people ask for help"
      description="Messages to people end with “Need a hand? Ask …”, and people without a phone are told who resets their password. Empty uses your Immich admin account."
    >
      <div class="grid gap-4 sm:grid-cols-2">
        <Field label="Name"><Input bind:value={store.helpContact.name} placeholder={store.immichAdmin.name || 'Your name'} /></Field>
        <Field label="Email"><Input type="email" bind:value={store.helpContact.email} placeholder={store.immichAdmin.email || 'you@example.com'} /></Field>
      </div>
      <Text size="small" color="muted">Messages say: Ask {store.contact.text}.</Text>
    </Panel>

    <Panel title="Phone tips" description={"Where {help_url} in messages points. Empty uses Immich's own page about phone backup."}>
      <Field label="Help page address">
        <Input type="url" bind:value={store.helpUrl} placeholder={store.server?.defaultHelpUrl} />
      </Field>
    </Panel>
  {/if}

  <Panel title="Time zone" description="Used for quiet hours and the dates in messages.">
    <div class="max-w-80" role="group" aria-label="Time zone">
      <Select options={Intl.supportedValuesOf('timeZone')} bind:value={store.timeZone} />
    </div>
  </Panel>

  <Panel title="Admin password">
    <Field label="Current password"><PasswordInput bind:value={current} autocomplete="current-password" /></Field>
    <Field label="New password" description="At least 8 characters."><PasswordInput bind:value={next} autocomplete="new-password" /></Field>
    <Field label="New password again" invalid={mismatch}><PasswordInput bind:value={repeat} autocomplete="new-password" /></Field>
    {#if mismatch}<Text size="small" color="danger">The two new passwords don't match.</Text>{/if}
    {#snippet footer()}
      <Button size="small" shape="round" disabled={!current || next.length < 8 || next !== repeat} onclick={savePassword}>Change password</Button>
    {/snippet}
  </Panel>

  <UpdatesPanel />

  <section id="about">
    <Panel title="About">
      <div class="flex items-center gap-4">
        <img src="/homelabineer.png" alt="" class="h-14" />
        <div>
          <p class="font-medium">immissing {store.server?.version ?? version}</p>
          <Text size="small" color="muted">Made by HomeLabineer. Free and open source, under the <Link href={links.license} target="_blank" rel="noreferrer">AGPL 3.0 or later</Link>.</Text>
        </div>
      </div>
      <ul class="flex flex-col gap-3">
        {#each about as { icon, label, href, text } (href)}
          <li class="flex gap-3">
            <Icon {icon} size="1.25rem" class="text-primary mt-0.5 shrink-0" aria-hidden />
            <div>
              <p class="text-sm">{label}</p>
              <Link {href} target={href.startsWith('http') ? '_blank' : undefined} rel="noreferrer" class="text-sm">{text}</Link>
              {#if href === links.issues}
                <Text size="small" color="muted" class="mt-1">Something wrong? A diagnostics report helps us find it, and leaves out names, addresses and keys.</Text>
                <Button size="small" shape="round" variant="outline" class="mt-2" loading={reporting} disabled={reporting} onclick={diagnostics}>Make a diagnostics report</Button>
              {/if}
            </div>
          </li>
        {/each}
      </ul>
      <Text size="small" color="muted">A community project, not affiliated with Immich. Built with Immich's own interface components and other <Link href="/licenses.txt" target="_blank">open source software</Link>.</Text>
    </Panel>
  </section>
</div>
