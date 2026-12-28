<script lang="ts">
  import { afterNavigate, goto } from '$app/navigation';
  import { api, type Session } from '#lib/api.ts';
  import Brand from '#lib/components/Brand.svelte';
  import { links, version } from '#lib/about.ts';
  import { timeAgo } from '#lib/format.ts';
  import { demo, store } from '#lib/store.svelte.ts';
  import { AppShell, AppShellHeader, AppShellSidebar, Button, Container, IconButton, Link, LoadingSpinner, NavbarGroup, NavbarItem, Text, ThemeSwitcher } from '@immich/ui';
  import { onMount } from 'svelte';
  import { mdiAccountMultipleOutline, mdiBellCogOutline, mdiCellphoneLink, mdiCogOutline, mdiHistory, mdiLogout, mdiMenu, mdiMessageTextOutline, mdiSendOutline, mdiShieldAccountOutline } from '@mdi/js';

  let { children } = $props();

  let failed = $state('');

  onMount(() => {
    if (demo) {
      return;
    }
    let stop: (() => void) | undefined;
    void (async () => {
      try {
        const session = await api.get<Session>('/api/session');
        if (session.setupNeeded) {
          return void goto('/setup');
        }
        if (!session.signedIn) {
          return void goto('/login');
        }
        await store.load();
        stop = store.startSync();
      } catch (error) {
        failed = error instanceof Error ? error.message : String(error);
      }
    })();
    return () => stop?.();
  });

  const signOut = async () => {
    if (!demo) {
      await api.post('/api/logout').catch(() => {});
    }
    await goto('/login');
  };

  let open = $state(innerWidth >= 768);
  afterNavigate(() => {
    if (innerWidth < 768) {
      open = false;
    }
  });

  const everyday = [
    { title: 'Users', href: '/users', icon: mdiAccountMultipleOutline },
    { title: 'Devices', href: '/devices', icon: mdiCellphoneLink },
    { title: 'History', href: '/history', icon: mdiHistory },
  ];
  // In the order a new admin needs them
  const setup = [
    { title: 'Channels', href: '/channels', icon: mdiSendOutline },
    { title: 'Alert rules', href: '/rules', icon: mdiBellCogOutline },
    { title: 'Messages', href: '/messages', icon: mdiMessageTextOutline },
    { title: 'Admin alerts', href: '/admin-alerts', icon: mdiShieldAccountOutline },
    { title: 'Settings', href: '/settings', icon: mdiCogOutline },
  ];
</script>

<AppShell>
  <AppShellHeader class="justify-between px-3 md:px-5">
    <div class="flex items-center gap-2">
      <IconButton icon={mdiMenu} aria-label="Menu" aria-expanded={open} variant="ghost" color="secondary" shape="round" onclick={() => (open = !open)} />
      <a href="/users" aria-label="immissing home"><Brand /></a>
    </div>
    <div class="flex items-center gap-1">
      {#if !demo && store.saveState !== 'idle'}
        <Text size="small" color={store.saveState === 'failed' ? 'danger' : 'muted'} class="me-2 hidden sm:block" role="status">
          {store.saveState === 'saving' ? 'Saving…' : store.saveState === 'failed' ? 'Not saved' : 'All changes saved'}
        </Text>
      {/if}
      <Button href={store.immichUrl} target="_blank" rel="noreferrer" variant="ghost" color="secondary" size="small" class="hidden sm:flex">Open Immich</Button>
      <ThemeSwitcher color="secondary" />
      <IconButton icon={mdiLogout} aria-label="Sign out" variant="ghost" color="secondary" shape="round" onclick={signOut} />
    </div>
  </AppShellHeader>

  <AppShellSidebar bind:open border={false} class="h-full">
    <nav class="flex h-full w-64 flex-col pe-4 pt-4" inert={!open}>
      {#each everyday as page (page.href)}
        <NavbarItem {...page} />
      {/each}
      <NavbarGroup title="Setup" class="pt-6 pb-2" color="muted" />
      {#each setup as page (page.href)}
        <NavbarItem {...page} />
      {/each}
      <div class="mt-auto flex flex-col items-start gap-2 p-5">
        <a href={links.source} target="_blank" rel="noreferrer" class="hover:text-primary flex items-center gap-2 text-sm">
          <img src="/homelabineer.png" alt="" class="h-6" />
          <span>by <span class="font-medium">HomeLabineer</span></span>
        </a>
        <Link href="/settings#about" class="text-xs" underline={false}>immissing {version} · About</Link>
      </div>
    </nav>
  </AppShellSidebar>

  {#if demo}
    <div class="bg-primary/10 px-4 py-2 text-center text-sm">
      Preview with made-up people. Nothing is connected and nothing is sent.
      <Link href="/setup">See first-time setup</Link>
    </div>
  {:else if store.server && !store.server.connected}
    <div class="bg-warning/15 px-4 py-2 text-center text-sm" role="status">
      Immich isn't connected yet. <Link href="/settings">Connect it in Settings</Link>
    </div>
  {:else if store.server?.problem}
    <div class="bg-danger/15 px-4 py-2 text-center text-sm" role="alert">
      {store.server.problem}{store.server.outageSince ? ` since ${timeAgo(store.server.outageSince, store.now)}` : ''}. Every clock is paused until it's fixed.
    </div>
  {:else if store.server}
    <div class="bg-primary/10 px-4 py-2 text-center text-sm" role="status">
      Beta: checks Immich every {store.server.checkEveryMinutes} minutes.
      {#if store.server.lastCheck}Last check {timeAgo(store.server.lastCheck, store.now)}.{/if}
    </div>
  {/if}
  <Container size="large" center class="p-4 pb-16 md:p-8">
    {#if store.loaded}
      {@render children()}
    {:else if failed}
      <Text color="danger">{failed}</Text>
    {:else}
      <div class="flex justify-center p-10"><LoadingSpinner size="large" /></div>
    {/if}
  </Container>
</AppShell>
