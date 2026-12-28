<script lang="ts">
  import { page } from '$app/state';
  import PageHeader from '#lib/components/PageHeader.svelte';
  import Panel from '#lib/components/Panel.svelte';
  import { channelDefs } from '#lib/channels.ts';
  import { defaultHelpUrl, defaultMessages, fill, kinds, placeholders, unknownPlaceholders } from '#lib/messages.ts';
  import { api } from '#lib/api.ts';
  import { demo, store } from '#lib/store.svelte.ts';
  import type { Audience, MessageKind } from '#lib/types.ts';
  import { Alert, Button, ButtonGroup, Field, Input, Label, modalManager, Select, Switch, Text, Textarea, toastManager } from '@immich/ui';
  import { tick } from 'svelte';

  let channelId = $state('');
  let audience = $state<Audience>(page.url.searchParams.get('to') === 'admin' ? 'admin' : 'user');
  let kind = $state<MessageKind>('alert');
  // svelte-ignore state_referenced_locally
  let personId = $state(store.users.find(({ watch }) => watch)?.id ?? store.users[0]?.id ?? '');
  let body = $state<HTMLTextAreaElement | null>(null);

  const channel = $derived(store.channels.find(({ id }) => id === channelId));
  const adminOnly = $derived(!!channel && !channelDefs[channel.type].user);
  const shownAudience = $derived<Audience>(adminOnly ? 'admin' : audience);
  const own = $derived(!channel || !!store.channelMessages[channelId]);

  const saved = $derived(store.message(channelId, shownAudience, kind));
  // Starts as the saved wording, and starts over whenever another message is picked
  let draft = $derived({ ...saved });
  const unknown = $derived(unknownPlaceholders(draft.subject, draft.body));

  const person = $derived(store.users.find(({ id }) => id === personId) ?? store.users[0]);
  const values = $derived(person ? store.values(person, shownAudience) : {});

  const setOwn = async (on: boolean) => {
    if (on) {
      store.channelMessages[channelId] = $state.snapshot(store.messages);
      return;
    }
    const confirmed = await modalManager.showDialog({
      title: `Drop the wording for ${channel?.name}?`,
      icon: false,
      prompt: 'Its own wording is deleted, and it goes back to the wording for all channels.',
      confirmText: 'Drop it',
    });
    if (confirmed) {
      delete store.channelMessages[channelId];
    }
  };

  const insert = async (key: string) => {
    const at = body?.selectionStart ?? draft.body.length;
    const end = body?.selectionEnd ?? at;
    const text = `{${key}}`;
    draft = { ...draft, body: draft.body.slice(0, at) + text + draft.body.slice(end) };
    await tick();
    body?.focus();
    body?.setSelectionRange(at + text.length, at + text.length);
  };

  // Edits save on their own once they can be filled in, so switching message loses nothing
  $effect(() => {
    const next = draft;
    if (!own || unknown.length > 0 || !next.body.trim() || (next.subject === saved.subject && next.body === saved.body)) {
      return;
    }
    const set = store.channelMessages[channelId] ?? store.messages;
    set[shownAudience][kind] = { ...next };
  });

  let testing = $state(false);
  const sendTest = async () => {
    if (demo) {
      toastManager.success({ title: 'Test sent (preview only)', description: 'It goes to you, filled in for the person you picked.' });
      return;
    }
    testing = true;
    try {
      await store.flush();
      const { results } = await api.post<{ results: { channel: string; ok: boolean; error: string }[] }>('/api/messages/test', {
        channelId,
        audience: shownAudience,
        kind,
        personId: person?.id,
        subject: draft.subject,
        body: draft.body,
      });
      await store.load();
      const failed = results.filter(({ ok }) => !ok);
      if (failed.length === 0) {
        toastManager.success({ title: 'Test sent to you', description: `As ${person?.name} would get it, by ${results.map(({ channel }) => channel).join(', ')}.` });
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

<PageHeader title="Messages" description="What gets sent. Each channel can have its own wording." />

<div class="mb-6 flex flex-wrap items-end gap-4">
  <div class="w-56" role="group" aria-label="Wording for">
    <Label label="Wording for" size="small" class="mb-1" />
    <Select
      options={[{ value: '', label: 'All channels' }, ...store.channels.map(({ id, name }) => ({ value: id, label: name }))]}
      bind:value={channelId}
    />
  </div>
  <ButtonGroup
    size="small"
    aria-label="Who it goes to"
    items={[
      { value: 'user', label: 'To the user', disabled: adminOnly },
      { value: 'admin', label: 'To the admin' },
    ]}
    bind:value={() => shownAudience, (value) => (audience = value)}
  />
  <ButtonGroup size="small" aria-label="Which message" class="max-w-full flex-wrap" items={kinds.map(({ key, label }) => ({ value: key, label }))} bind:value={kind} />
</div>

{#if channel}
  <div class="mb-6 rounded-2xl border p-4">
    <Field label="Own wording for {channel.name}" description={own ? 'Switch off to go back to the wording for all channels.' : 'Uses the wording for all channels.'}>
      <Switch bind:checked={() => own, setOwn} />
    </Field>
  </div>
{/if}

<div class="grid items-start gap-6 lg:grid-cols-2">
  <Panel title={kinds.find(({ key }) => key === kind)!.label} description={kinds.find(({ key }) => key === kind)!.help}>
    <Field label="Subject" readOnly={!own}><Input bind:value={() => draft.subject, (subject) => (draft = { ...draft, subject: subject ?? '' })} /></Field>
    <Field label="Message" readOnly={!own}>
      <Textarea bind:ref={body} rows={6} bind:value={() => draft.body, (text) => (draft = { ...draft, body: text ?? '' })} />
    </Field>
    {#if own}
      <div>
        <Text size="small" color="muted" class="mb-2">Add a detail that gets filled in:</Text>
        <div class="flex flex-wrap gap-1.5">
          {#each placeholders as { key, help } (key)}
            <button type="button" title={help} class="hover:border-primary hover:text-primary rounded-lg border px-2 py-1 font-mono text-xs" onclick={() => insert(key)}>{`{${key}}`}</button>
          {/each}
        </div>
      </div>
    {/if}
    {#if unknown.length > 0}
      <Alert color="danger" size="small" title="immissing can't fill in {unknown.map((key) => `{${key}}`).join(', ')}" />
    {/if}
    {#snippet footer()}
      <Button size="small" shape="round" variant="ghost" color="secondary" disabled={!own} onclick={() => (draft = defaultMessages()[shownAudience][kind])}>Reset to default</Button>
      <Text size="small" color={unknown.length > 0 || !draft.body.trim() ? 'danger' : 'muted'} class="me-auto">
        {!own ? '' : unknown.length > 0 ? 'Not saved until it can be filled in' : !draft.body.trim() ? 'Not saved: the message is empty' : 'Saves as you type'}
      </Text>
    {/snippet}
  </Panel>

  <Panel title="Preview" description="Filled in for one person. The test goes to you only.">
    <div class="w-56" role="group" aria-label="Preview about">
      <Select options={store.users.map(({ id, name }) => ({ value: id, label: name }))} bind:value={personId} />
    </div>
    <div class="bg-subtle rounded-xl p-4" aria-live="polite">
      <p class="font-semibold break-words">{fill(draft.subject, values)}</p>
      <p class="mt-2 break-words whitespace-pre-wrap">{fill(draft.body, values)}</p>
    </div>
    {#snippet footer()}
      <Button
        size="small"
        shape="round"
        variant="outline"
        disabled={!person || unknown.length > 0 || !draft.body.trim() || store.adminChannels.length === 0 || testing}
        loading={testing}
        title={store.adminChannels.length === 0 ? 'No channel reaches you yet' : undefined}
        onclick={sendTest}>Send test to me</Button
      >
    {/snippet}
  </Panel>
</div>

<div class="mt-6">
  <Panel title="Details used in messages" description="The same for every message and channel.">
    <div class="flex flex-col gap-2">
      <Text fontWeight="medium">Who people ask for help</Text>
      <div class="grid gap-4 sm:grid-cols-2">
        <Field label="Name"><Input bind:value={store.helpContact.name} placeholder={store.immichAdmin.name || 'Your name'} /></Field>
        <Field label="Email"><Input type="email" bind:value={store.helpContact.email} placeholder={store.immichAdmin.email || 'you@example.com'} /></Field>
      </div>
      <Text size="small" color="muted">Messages say: Ask {store.contact.text}. Leave both empty to use your Immich admin account.</Text>
    </div>
    <Field label="Phone tips page" description={"Where {help_url} points. Leave it empty to use Immich's own page about phone backup."}>
      <Input type="url" bind:value={store.helpUrl} placeholder={store.server?.defaultHelpUrl ?? defaultHelpUrl} />
    </Field>
  </Panel>
</div>
