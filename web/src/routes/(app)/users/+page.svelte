<script lang="ts">
  import PageHeader from '#lib/components/PageHeader.svelte';
  import StatusBadge from '#lib/components/StatusBadge.svelte';
  import { timeAgo } from '#lib/format.ts';
  import { demo, store } from '#lib/store.svelte.ts';
  import type { StatusKey, User } from '#lib/types.ts';
  import { Avatar, Button, Icon, Link, Switch, Text, toastManager } from '@immich/ui';
  import { mdiAccountSyncOutline, mdiCellphoneRemove, mdiChevronRight, mdiShieldAccountOutline } from '@mdi/js';

  const order: StatusKey[] = ['overdue', 'noPhone', 'quiet', 'waiting', 'ok', 'snoozed', 'off'];
  const people = $derived(
    // Keep the order steady while switches are flipped
    [...store.users].sort((a, b) => place(a) - place(b)),
  );
  const rank: Record<string, number> = Object.fromEntries(store.users.map((person) => [person.id, order.indexOf(store.status(person))]));
  // People found by a refresh fall in by their status
  const place = (person: User) => rank[person.id] ?? order.indexOf(store.status(person));

  const missing = $derived(store.users.filter((person) => store.status(person) === 'overdue').length);
  const watched = $derived(store.users.filter(({ watch }) => watch).length);

  let refreshing = $state(false);
  const refresh = async () => {
    if (demo) {
      toastManager.info({ title: 'Users are up to date', description: 'New Immich users are added switched off.' });
      return;
    }
    refreshing = true;
    try {
      await store.refresh();
      if (store.server?.problem) {
        toastManager.danger({ title: store.server.problem, description: 'Every clock is paused until it works again.' });
      } else {
        toastManager.success({ title: 'Checked Immich just now', description: 'New Immich users are added switched off.' });
      }
    } catch (error) {
      toastManager.danger({ title: "Couldn't check Immich", description: error instanceof Error ? error.message : String(error) });
    } finally {
      refreshing = false;
    }
  };

  const toYou = $derived(store.users.filter((person) => store.adminOnly(person)).length);
</script>

<PageHeader
  title="Users"
  description="{missing === 0 ? 'Nobody is missing' : `${missing} missing`} · {watched} of {store.users.length} watched{toYou > 0 ? ` · ${toYou} only reach you` : ''}"
>
  {#snippet actions()}
    <Button
      size="small"
      variant="outline"
      color="secondary"
      shape="round"
      leadingIcon={mdiAccountSyncOutline}
      disabled={refreshing}
      onclick={refresh}
    >
      Refresh from Immich
    </Button>
  {/snippet}
</PageHeader>

<p class="mb-4 flex items-start gap-2 text-sm">
  <Icon icon={mdiShieldAccountOutline} size="1.1rem" class="text-primary mt-px shrink-0" aria-hidden />
  <span>{store.adminSummary} <Link href="/admin-alerts">Change</Link></span>
</p>

<div class="@container">
<div class="hidden grid-cols-[1fr_9rem_9rem_9.5rem_7rem] gap-4 px-4 pb-2 text-sm font-medium @3xl:grid" aria-hidden="true">
  <span>Name</span><span>Last upload</span><span>App last seen</span><span>Status</span><span class="text-end">Watch</span>
</div>

<ul class="divide-y overflow-hidden rounded-2xl border">
  {#each people as person (person.id)}
    {const appLastSeen = $derived(store.appLastSeen(person))}
    <li class="hover:bg-subtle relative grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-2 p-4 @3xl:grid-cols-[1fr_9rem_9rem_9.5rem_7rem]">
      <a href="/users/{person.id}" class="flex min-w-0 items-center gap-3 after:absolute after:inset-0">
        <Avatar name={person.name} color={person.watch ? 'primary' : 'gray'} />
        <span class="min-w-0">
          <span class="block truncate font-medium">{person.name}</span>
          <Text size="small" color="muted" class="truncate">{person.email}</Text>
          {#if store.adminOnly(person)}
            <span class="text-warning flex items-center gap-1 text-sm">
              <Icon icon={mdiShieldAccountOutline} size="1rem" class="shrink-0" aria-hidden />Alerts go to you only
            </span>
          {:else if person.watch}
            <Text size="small" color="muted">Alerts go to them by {store.reachable(person).map(({ name }) => name).join(' and ')}</Text>
          {/if}
          {#if person.watch && !store.phoneSignedIn(person)}
            <span class="text-warning flex items-center gap-1 text-sm">
              <Icon icon={mdiCellphoneRemove} size="1rem" class="shrink-0" aria-hidden />No phone signed in
            </span>
          {/if}
        </span>
      </a>
      <Text size="small" class="hidden @3xl:block">
        {person.lastUpload ? timeAgo(person.lastUpload, store.now) : 'None seen yet'}
      </Text>
      <Text size="small" color="muted" class="hidden @3xl:block">
        {appLastSeen ? timeAgo(appLastSeen, store.now) : 'Never'}
      </Text>
      <div class="order-last col-span-2 flex flex-wrap items-center gap-2 ps-13 @3xl:order-none @3xl:col-span-1 @3xl:ps-0">
        <StatusBadge {person} />
        <Text size="small" color="muted" class="@3xl:hidden">
          {person.lastUpload ? `Uploaded ${timeAgo(person.lastUpload, store.now)}` : 'No upload seen yet'}
        </Text>
      </div>
      <div class="relative z-1 flex items-center justify-end gap-2">
        <Switch bind:checked={person.watch} aria-label="Watch {person.name}" />
        <Icon icon={mdiChevronRight} size="1.25rem" class="text-muted hidden @3xl:block" aria-hidden />
      </div>
    </li>
  {/each}
</ul>
</div>
