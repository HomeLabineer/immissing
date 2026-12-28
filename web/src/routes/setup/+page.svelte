<script lang="ts">
  import { goto } from '$app/navigation';
  import { api, type Session } from '#lib/api.ts';
  import { channelDefs, channelTypes } from '#lib/channels.ts';
  import { missingFields, newChannel } from '#lib/channel-edit.ts';
  import Brand from '#lib/components/Brand.svelte';
  import ChannelFields from '#lib/components/ChannelFields.svelte';
  import ConnectionForm from '#lib/components/ConnectionForm.svelte';
  import { demo, store } from '#lib/store.svelte.ts';
  import type { Channel, ChannelType, ServerStatus } from '#lib/types.ts';
  import { Alert, Avatar, Button, Card, CardBody, Field, Heading, Icon, Input, Label, Link, PasswordInput, Select, Switch, Text } from '@immich/ui';
  import { onMount } from 'svelte';
  import { mdiAlertCircleOutline, mdiCheckCircleOutline } from '@mdi/js';

  const steps = [
    { title: 'Create your login', help: 'The setup code is in the container log. It proves this is your server.' },
    { title: 'Connect Immich', help: 'immissing reads who is on your server and when they last uploaded.' },
    { title: 'Add a channel', help: 'How messages go out. You can add more later.' },
    { title: 'Choose who to watch', help: 'Everyone starts switched off, so nobody gets a message by surprise.' },
  ];

  let step = $state(0);
  let code = $state('');
  let username = $state('admin');
  let password = $state('');
  let url = $state('');
  let apiKey = $state('');
  let connected = $state(false);
  let urlFromEnv = $state(false);
  let keyFromSecret = $state(false);
  let channel = $state<Channel>(newChannel('email'));
  let tested = $state<{ ok: boolean; message: string } | null>(null);
  let testing = $state(false);
  let chosen = $state<Record<string, boolean>>({});
  const count = $derived(Object.values(chosen).filter(Boolean).length);

  let error = $state('');
  let busy = $state(false);

  onMount(async () => {
    if (demo) {
      return;
    }
    const session = await api.get<Session>('/api/session').catch(() => null);
    // Already claimed: this page only runs once
    if (session && !session.setupNeeded) {
      await goto(session.signedIn ? '/users' : '/login');
    }
  });

  const checkConnection = demo ? undefined : (url: string, apiKey: string) => api.post<{ ok: boolean; message: string }>('/api/immich/check', { url, apiKey });

  /** Saves the channel so far, then sends a test through it. */
  const sendSetupTest = async () => {
    if (demo) {
      tested = { ok: true, message: 'Sent (preview only)' };
      return;
    }
    testing = true;
    try {
      await api.put('/api/channels', { channels: [channel] });
      const { results } = await api.post<{ results: { ok: boolean; error: string }[] }>(`/api/channels/${encodeURIComponent(channel.id)}/test`);
      tested = results[0].ok ? { ok: true, message: 'Sent. Check your inbox.' } : { ok: false, message: results[0].error };
    } catch (e) {
      tested = { ok: false, message: e instanceof Error ? e.message : String(e) };
    } finally {
      testing = false;
    }
  };

  /** Saves what the current step asked for. The demo saves nothing. */
  const saveStep = async () => {
    if (demo) {
      return;
    }
    if (step === 0) {
      await api.post('/api/setup', { code, username, password });
      password = '';
      // Parts of the connection can come from the container's settings
      const { status, immichUrl } = await api.get<{ status: ServerStatus; immichUrl: string }>('/api/state');
      urlFromEnv = status.urlFromEnv;
      keyFromSecret = status.keyFromSecret;
      url ||= immichUrl;
    } else if (step === 1) {
      store.apply(await api.put('/api/immich', { url, apiKey }));
      apiKey = '';
    } else if (step === 2) {
      await api.put('/api/channels', { channels: [channel] });
    } else {
      await Promise.all(Object.entries(chosen).filter(([, on]) => on).map(([id]) => api.put(`/api/users/${encodeURIComponent(id)}`, { watch: true })));
    }
  };

  const ready = $derived(
    [code.trim().length > 0 && username.trim().length > 0 && password.length >= 8, connected, missingFields(channel).length === 0, true][step],
  );

  const forward = async (event: SubmitEvent) => {
    event.preventDefault();
    if (!ready || busy) {
      return;
    }
    busy = true;
    error = '';
    try {
      await saveStep();
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
      return;
    } finally {
      busy = false;
    }
    if (step < steps.length - 1) {
      step++;
      return;
    }
    await goto('/users');
  };
</script>

<svelte:head><title>Set up immissing</title></svelte:head>

<main class="flex min-h-dvh flex-col items-center gap-6 p-4 py-10">
  <Brand size="large" />
  <Card class="max-w-xl">
    <CardBody class="p-6">
      <form class="flex flex-col gap-5" onsubmit={forward}>
        <div class="flex flex-col gap-2">
          <Text size="small" color="muted">Step {step + 1} of {steps.length}</Text>
          <Heading tag="h1" size="small" fontWeight="semi-bold">{steps[step].title}</Heading>
          <Text size="small" color="muted">{steps[step].help}</Text>
        </div>

        {#if error}<Alert color="danger" size="small" title={error} />{/if}

        {#if step === 0}
          <Field label="Setup code"><Input bind:value={code} placeholder="XXXX-XXXX" autocomplete="off" class="font-mono" /></Field>
          <Field label="Username"><Input bind:value={username} autocomplete="username" /></Field>
          <Field label="Password" description="At least 8 characters."><PasswordInput bind:value={password} autocomplete="new-password" /></Field>
        {:else if step === 1}
          <ConnectionForm bind:url bind:apiKey bind:checked={connected} {urlFromEnv} {keyFromSecret} onCheck={checkConnection} />
        {:else if step === 2}
          <div role="group" aria-label="Service">
            <Label label="Service" size="small" class="mb-1" />
            <Select
              options={channelTypes.map((value) => ({ value, label: channelDefs[value].label }))}
              bind:value={
                () => channel.type,
                (type) => {
                  channel = newChannel(type as ChannelType);
                  tested = null;
                }
              }
            />
          </div>
          <ChannelFields bind:channel />
          <div class="flex items-center gap-3">
            <Button
              size="small"
              shape="round"
              variant="outline"
              disabled={missingFields(channel).length > 0 || !channel.adminAddress || testing}
              loading={testing}
              onclick={sendSetupTest}>Send me a test</Button
            >
            {#if tested}
              <span class="flex items-center gap-1 text-sm {tested.ok ? 'text-success' : 'text-danger'}" role="status">
                <Icon icon={tested.ok ? mdiCheckCircleOutline : mdiAlertCircleOutline} size="1.1rem" class="shrink-0" aria-hidden />
                {tested.message}
              </span>
            {/if}
          </div>
        {:else}
          <ul class="divide-y rounded-2xl border">
            {#each store.users as person (person.id)}
              <li class="flex items-center gap-3 p-3">
                <Avatar name={person.name} size="small" color={chosen[person.id] ? 'primary' : 'gray'} />
                <div class="min-w-0 grow">
                  <p class="truncate font-medium">{person.name}</p>
                  <Text size="small" color="muted" class="truncate">{person.email}</Text>
                </div>
                <Switch bind:checked={() => chosen[person.id] ?? false, (on) => (chosen[person.id] = on)} aria-label="Watch {person.name}" />
              </li>
            {/each}
          </ul>
          <Text size="small" color="muted">First alerts go out after {store.rules.alertAfter.amount} days without an upload, counted from now. You can change that under Alert rules.</Text>
        {/if}

        <div class="flex items-center justify-between gap-2 pt-2">
          <!-- The login and the connection are saved as soon as you go on, so there's no going back to them -->
          <Button type="button" shape="round" variant="ghost" color="secondary" disabled={step === 0 || (!demo && step <= 2)} onclick={() => step--}>Back</Button>
          <div class="flex items-center gap-2">
            {#if step === 2}<Button type="button" shape="round" variant="ghost" onclick={() => step++}>Skip for now</Button>{/if}
            <Button type="submit" shape="round" disabled={!ready || busy} loading={busy}>
              {step < steps.length - 1 ? 'Next' : count === 0 ? 'Finish without watching anyone' : `Watch ${count} ${count === 1 ? 'person' : 'people'}`}
            </Button>
          </div>
        </div>
      </form>
    </CardBody>
  </Card>
  {#if demo}
    <Text size="small" color="muted">Preview: use any values. <Link href="/users">Back to the panel</Link></Text>
  {/if}
</main>
