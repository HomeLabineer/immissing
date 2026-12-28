<script lang="ts">
  import { page } from '$app/state';
  import { api } from '#lib/api.ts';
  import DeviceList from '#lib/components/DeviceList.svelte';
  import HistoryList from '#lib/components/HistoryList.svelte';
  import { groupHistory } from '#lib/history.ts';
  import Panel from '#lib/components/Panel.svelte';
  import RulesForm from '#lib/components/RulesForm.svelte';
  import StatusBadge from '#lib/components/StatusBadge.svelte';
  import { channelDefs } from '#lib/channels.ts';
  import { dateTime, inWords, shortDate, timeAgo } from '#lib/format.ts';
  import { defaultRules, demo, store } from '#lib/store.svelte.ts';
  import { Avatar, Button, Field, Heading, Icon, Input, Link, modalManager, PasswordInput, Switch, Text, toastManager } from '@immich/ui';
  import { mdiAlertCircleOutline, mdiArrowLeft, mdiCheckDecagramOutline, mdiHelpCircleOutline, mdiInformationOutline } from '@mdi/js';

  const person = $derived(store.users.find(({ id }) => id === page.params.id));
  const status = $derived(person && store.status(person));
  const devices = $derived(person ? store.devicesOf(person) : []);
  const appLastSeen = $derived(person ? store.appLastSeen(person) : null);
  const rules = $derived(person ? store.rulesFor(person) : defaultRules());
  const messages = $derived(person ? groupHistory(store.history, store.users).filter((group) => group.personId === person.id) : []);
  const personal = $derived(store.channels.filter((channel) => channelDefs[channel.type].user));

  const snooze = (days: number) => {
    const until = new Date();
    until.setDate(until.getDate() + days);
    person!.snoozedUntil = until;
    toastManager.success({ title: 'Snoozed', description: `Nothing goes out about ${person!.name} until ${shortDate(until)}.` });
  };

  /** Going back to the defaults deletes this person's own rules, so ask first */
  const useDefaults = async (on: boolean) => {
    if (!on) {
      person!.rules = $state.snapshot(store.rules);
      return;
    }
    const confirmed = await modalManager.showDialog({
      title: `Drop ${person!.name}'s own rules?`,
      icon: false,
      prompt: 'They go back to the server defaults. Their own settings are deleted.',
      confirmText: 'Use the defaults',
    });
    if (confirmed) {
      person!.rules = null;
    }
  };

  /** Which channel's test or verify is running */
  let busy = $state('');

  const message = (error: unknown) => (error instanceof Error ? error.message : String(error));

  const setOn = (channelId: string, on: boolean) => {
    const entry = person!.reach[channelId];
    person!.reach[channelId] = entry ? { ...entry, on } : { on, address: '' };
  };

  const setAddress = (channelId: string, address: string) => {
    // A new address has to be tested and verified again
    person!.reach[channelId] = { ...person!.reach[channelId], address, saved: false, tested: false, verified: false };
  };

  const sendTest = async (channelId: string) => {
    const name = store.channels.find(({ id }) => id === channelId)?.name ?? 'that channel';
    if (demo) {
      person!.reach[channelId] = { ...person!.reach[channelId], tested: true };
      toastManager.success({ title: 'Test sent (preview only)', description: `Ask ${person!.name.split(' ')[0]} whether it arrived.` });
      return;
    }
    busy = channelId;
    try {
      const [result] = await store.test(`/api/users/${encodeURIComponent(person!.id)}/channels/${encodeURIComponent(channelId)}/test`);
      if (result.ok) {
        toastManager.success({ title: `Test sent by ${name}`, description: `Ask ${person!.name.split(' ')[0]} whether it arrived, then click They got it.` });
      } else {
        toastManager.danger({ title: `${name} didn't send`, description: result.error });
      }
    } catch (error) {
      toastManager.danger({ title: "Couldn't send a test", description: message(error) });
    } finally {
      busy = '';
    }
  };

  /** Channels switched on for them that have an address, verified or not */
  const switchedOn = $derived(person ? store.channels.filter((channel) => channel.enabled && channelDefs[channel.type].user && store.address(person, channel)) : []);

  const alertNow = async () => {
    const where = switchedOn.map((channel) => `${channel.name} (${store.address(person!, channel)})`).join(', ');
    const confirmed = await modalManager.showDialog({
      title: `Send ${person!.name.split(' ')[0]} the alert now?`,
      icon: false,
      prompt: `It goes to ${where}, verified or not. Reminders then follow your rules from today.`,
      confirmText: 'Send it',
    });
    if (!confirmed) {
      return;
    }
    if (demo) {
      toastManager.success({ title: 'Alert sent (preview only)' });
      return;
    }
    busy = 'alert';
    try {
      const results = await store.test(`/api/users/${encodeURIComponent(person!.id)}/alert-now`);
      const failed = results.filter(({ ok }) => !ok);
      if (failed.length === 0) {
        toastManager.success({ title: `Alert sent to ${person!.name.split(' ')[0]}`, description: 'Once they say it arrived, click They got it.' });
      } else {
        toastManager.danger({ title: `${failed.map(({ channel }) => channel).join(', ')} didn't send`, description: failed[0].error });
      }
    } catch (error) {
      toastManager.danger({ title: "Couldn't send the alert", description: message(error) });
    } finally {
      busy = '';
    }
  };

  const verify = async (channelId: string) => {
    if (demo) {
      person!.reach[channelId] = { ...person!.reach[channelId], verified: true };
      return;
    }
    busy = channelId;
    try {
      await store.flush();
      await api.post(`/api/users/${encodeURIComponent(person!.id)}/channels/${encodeURIComponent(channelId)}/verify`);
      await store.load();
      toastManager.success({ title: 'Verified', description: `Alerts about ${person!.name} now go to them on this channel.` });
    } catch (error) {
      toastManager.danger({ title: "Couldn't verify", description: message(error) });
    } finally {
      busy = '';
    }
  };
</script>

<svelte:head><title>{person?.name ?? 'Not found'} · immissing</title></svelte:head>

<div class="-ms-3 mb-4 flex">
  <Button href="/users" variant="ghost" color="secondary" size="small" shape="round" leadingIcon={mdiArrowLeft}>Users</Button>
</div>

{#if !person}
  <Heading tag="h1" size="small">No such user</Heading>
  <Text class="mt-2">They may have been removed from Immich. <Link href="/users">Back to users</Link></Text>
{:else}
  <div class="mb-6 flex flex-wrap items-center gap-4">
    <Avatar name={person.name} size="giant" color={person.watch ? 'primary' : 'gray'} />
    <div class="min-w-0 grow">
      <Heading tag="h1" size="medium" fontWeight="semi-bold">{person.name}</Heading>
      <Text color="muted" size="small" class="mt-1">{person.email}</Text>
    </div>
    <StatusBadge {person} />
  </div>

  <div class="flex flex-col gap-6">
    <Panel title="Backup">
      <dl class="grid gap-4 sm:grid-cols-3">
        <div>
          <dt class="text-sm text-gray-600 dark:text-gray-400">Last upload</dt>
          <dd class="font-medium">{person.lastUpload ? timeAgo(person.lastUpload, store.now) : 'None seen yet'}</dd>
          <dd class="text-sm text-gray-600 dark:text-gray-400">
            {person.lastUpload
              ? dateTime(person.lastUpload)
              : person.quietSince && person.quietSince < person.watchedSince
                ? `Counting from ${shortDate(person.quietSince)}, their last contact with Immich`
                : `Watching since ${shortDate(person.watchedSince)}`}
          </dd>
        </div>
        <div>
          <dt class="text-sm text-gray-600 dark:text-gray-400">App last seen</dt>
          <dd class="font-medium">{appLastSeen ? timeAgo(appLastSeen, store.now) : 'Never'}</dd>
          {#if appLastSeen}<dd class="text-sm text-gray-600 dark:text-gray-400">{dateTime(appLastSeen)}</dd>{/if}
        </div>
        <div>
          <dt class="text-sm text-gray-600 dark:text-gray-400">Photos and videos</dt>
          <dd class="font-medium">{person.items.toLocaleString()}</dd>
        </div>
      </dl>
      {#if status === 'overdue' || status === 'noPhone' || status === 'quiet'}
        <div class="flex gap-2 text-sm">
          <Icon icon={mdiInformationOutline} size="1.25rem" class="text-primary mt-px shrink-0" aria-hidden />
          <span>{store.hint(person)}</span>
        </div>
      {/if}
      <Field label="Watch" description={store.next(person)}>
        <Switch bind:checked={person.watch} />
      </Field>
      {#if person.watch}
        <div class="flex flex-wrap items-center gap-2">
          {#if status === 'snoozed'}
            <Button size="small" shape="round" variant="outline" onclick={() => (person.snoozedUntil = null)}>End snooze</Button>
          {:else}
            <Text size="small" class="me-1">Snooze for</Text>
            <Button size="small" shape="round" variant="outline" color="secondary" onclick={() => snooze(3)}>3 days</Button>
            <Button size="small" shape="round" variant="outline" color="secondary" onclick={() => snooze(7)}>1 week</Button>
            <Button size="small" shape="round" variant="outline" color="secondary" onclick={() => snooze(14)}>2 weeks</Button>
          {/if}
        </div>
      {/if}
    </Panel>

    <Panel title="Messages" description={store.next(person)}>
      {#if messages.length === 0}
        <Text color="muted">Nothing has been sent about {person.name} yet.</Text>
      {:else}
        <HistoryList groups={messages.slice(0, 5)} />
        {#if messages.length > 5}<Link href="/history?person={encodeURIComponent(person.id)}" class="text-sm">All {messages.length} in History</Link>{/if}
      {/if}
    </Panel>

    <Panel title="Devices" description="When each one last connected to Immich, not when it last uploaded.">
      {#if devices.length === 0}
        <Text color="muted">No phone or browser is signed in to Immich for them. They may have a new phone that isn't set up yet.</Text>
      {:else}
        <DeviceList {devices} />
      {/if}
    </Panel>

    <Panel
      title="How to reach them"
      description={store.reachable(person).length > 0
        ? `Their alerts go to them by ${store.reachable(person).map(({ name }) => name).join(' and ')}.`
        : 'Their alerts go to you until a channel of their own is switched on and verified.'}
    >
      {#if personal.length === 0}
        <Text>No channel can message people yet. <Link href="/channels">Add one</Link></Text>
      {/if}
      {#each personal as channel (channel.id)}
        {const def = $derived(channelDefs[channel.type].user!)}
        {const entry = $derived(person.reach[channel.id])}
        <div class="flex flex-col gap-3">
          <Field label={channel.name} description={channel.enabled ? undefined : 'This channel is switched off for everyone.'}>
            <Switch bind:checked={() => !!entry?.on, (on) => setOn(channel.id, on)} />
          </Field>
          {#if entry?.on}
            <Field label={def.label} description={def.description}>
              {#if def.secret}
                <PasswordInput
                  bind:value={() => entry.address, (value) => setAddress(channel.id, value ?? '')}
                  autocomplete="off"
                  placeholder={entry.saved ? 'Saved. Type to replace' : undefined}
                />
              {:else}
                <Input
                  bind:value={() => entry.address, (value) => setAddress(channel.id, value ?? '')}
                  placeholder={channel.type === 'email' ? person.email : def.placeholder}
                />
              {/if}
            </Field>
            <div class="flex flex-wrap items-center gap-2 text-sm">
              {#if entry.verified}
                <Icon icon={mdiCheckDecagramOutline} size="1.1rem" class="text-success shrink-0" aria-hidden />
                <span>Verified{entry.verifiedAt ? ` ${shortDate(new Date(entry.verifiedAt))}` : ''}. Their alerts go here.</span>
                <Button size="tiny" shape="round" variant="ghost" color="secondary" disabled={busy === channel.id} onclick={() => sendTest(channel.id)}>Send another test</Button>
              {:else if entry.tested}
                <Icon icon={mdiHelpCircleOutline} size="1.1rem" class="text-warning shrink-0" aria-hidden />
                <span>Test sent. Did it arrive?</span>
                <Button size="small" shape="round" disabled={busy === channel.id} loading={busy === channel.id} onclick={() => verify(channel.id)}>They got it</Button>
                <Button size="small" shape="round" variant="ghost" color="secondary" disabled={busy === channel.id} onclick={() => sendTest(channel.id)}>Send again</Button>
              {:else}
                <Icon icon={mdiAlertCircleOutline} size="1.1rem" class="text-warning shrink-0" aria-hidden />
                <span>Not verified yet, so their alerts still go to you.</span>
                <Button
                  size="small"
                  shape="round"
                  variant="outline"
                  disabled={!channel.enabled || !store.address(person, channel) || busy === channel.id}
                  loading={busy === channel.id}
                  onclick={() => sendTest(channel.id)}>Send them a test</Button
                >
              {/if}
            </div>
          {/if}
        </div>
      {/each}
      {#snippet footer()}
        <Text size="small" color="muted" class="me-auto">Sends their alert now on the channels switched on above.</Text>
        <Button size="small" shape="round" variant="outline" disabled={switchedOn.length === 0 || busy === 'alert'} loading={busy === 'alert'} title={switchedOn.length === 0 ? 'Switch a channel on for them first' : undefined} onclick={alertNow}>Send alert now</Button>
      {/snippet}
    </Panel>

    <Panel title="Alert rules">
      <Field
        label="Use the server defaults"
        description="Alert after {inWords(store.rules.alertAfter)}, repeat every {inWords(store.rules.repeatEvery)}."
      >
        <Switch
          bind:checked={() => person.rules === null, useDefaults}
        />
      </Field>
      {#if person.rules}
        <hr />
        <RulesForm bind:rules={person.rules} />
      {/if}
    </Panel>
  </div>
{/if}
