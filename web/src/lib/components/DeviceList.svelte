<script lang="ts">
  import RenameDeviceModal from '#lib/components/RenameDeviceModal.svelte';
  import { dateTime, fullDate, timeAgo } from '#lib/format.ts';
  import { store } from '#lib/store.svelte.ts';
  import type { Device, DeviceStatusKey } from '#lib/types.ts';
  import { Badge, Icon, IconButton, Link, modalManager, Text, toastManager, type Color } from '@immich/ui';
  import { mdiCellphone, mdiPencilOutline, mdiTrashCanOutline, mdiWeb } from '@mdi/js';

  type Props = { devices: Device[]; showPerson?: boolean };
  let { devices, showPerson = false }: Props = $props();

  // Browsers get no badge: a quiet browser says nothing about backup
  const looks: Record<DeviceStatusKey, { label: string; color: Color } | null> = {
    connected: { label: 'In contact', color: 'success' },
    quiet: { label: 'Quiet', color: 'warning' },
    gone: { label: 'Signed out', color: 'secondary' },
    browser: null,
  };

  const details = (device: Device) =>
    [
      device.nickname && device.model,
      device.system,
      device.appVersion && `app ${device.appVersion}`,
      `signed in ${fullDate(device.signedIn)}`,
    ]
      .filter(Boolean)
      .join(' · ');

  const rename = async (device: Device) => {
    const nickname = await modalManager.show(RenameDeviceModal, { device });
    if (nickname !== undefined) {
      device.nickname = nickname;
    }
  };

  const forget = async (device: Device) => {
    const name = store.deviceName(device);
    const confirmed = await modalManager.showDialog({
      title: `Forget ${name}?`,
      icon: false,
      prompt: 'It leaves this list. If it signs in to Immich again, it comes back as a new device.',
      confirmText: 'Forget',
    });
    if (confirmed) {
      store.devices = store.devices.filter(({ id }) => id !== device.id);
      toastManager.success({ title: `${name} forgotten` });
    }
  };
</script>

<ul class="divide-y rounded-2xl border">
  {#each devices as device (device.id)}
    {const status = $derived(store.deviceStatus(device))}
    {const look = $derived(looks[status])}
    {const person = $derived(store.users.find(({ id }) => id === device.userId))}
    <li class="flex items-center gap-3 p-4">
      <Icon icon={device.kind === 'phone' ? mdiCellphone : mdiWeb} size="1.5rem" class="shrink-0 {status === 'gone' ? 'text-gray-500' : 'text-primary'}" aria-hidden />
      <div class="grid min-w-0 grow gap-x-4 gap-y-1 md:grid-cols-[1fr_9rem_6.5rem] md:items-center">
        <div class="min-w-0">
          <p class="font-medium break-words">{store.deviceName(device)}</p>
          {#if showPerson && person}<Link href="/users/{person.id}" class="text-sm">{person.name}</Link>{/if}
          <Text size="small" color="muted">{details(device)}</Text>
        </div>
        <p class="text-sm" title={dateTime(device.lastSeen)}><span class="md:hidden">Last connected{' '}</span>{timeAgo(device.lastSeen, store.now)}</p>
        {#if look}<Badge size="small" color={look.color} class="justify-self-start whitespace-nowrap">{look.label}</Badge>{/if}
      </div>
      <div class="flex shrink-0 items-center">
        <IconButton icon={mdiPencilOutline} size="small" shape="round" variant="ghost" color="secondary" aria-label="Rename {store.deviceName(device)}" onclick={() => rename(device)} />
        {#if status === 'gone'}
          <IconButton icon={mdiTrashCanOutline} size="small" shape="round" variant="ghost" color="secondary" aria-label="Forget {store.deviceName(device)}" onclick={() => forget(device)} />
        {/if}
      </div>
    </li>
  {/each}
</ul>
