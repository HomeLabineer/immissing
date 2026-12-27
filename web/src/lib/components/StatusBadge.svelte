<script lang="ts">
  import { shortDate } from '#lib/format.ts';
  import { store } from '#lib/store.svelte.ts';
  import type { StatusKey, User } from '#lib/types.ts';
  import { Badge, type Color } from '@immich/ui';
  import { mdiAlertCircleOutline, mdiBellSleepOutline, mdiCellphoneRemove, mdiCheckCircleOutline, mdiClockAlertOutline, mdiEyeOffOutline, mdiTimerSandEmpty } from '@mdi/js';

  let { person }: { person: User } = $props();

  const looks: Record<StatusKey, { label: string; color: Color; icon: string }> = {
    ok: { label: 'Backing up', color: 'success', icon: mdiCheckCircleOutline },
    waiting: { label: 'No upload yet', color: 'secondary', icon: mdiTimerSandEmpty },
    noPhone: { label: 'Not backing up', color: 'warning', icon: mdiCellphoneRemove },
    quiet: { label: 'Getting quiet', color: 'warning', icon: mdiClockAlertOutline },
    overdue: { label: 'Missing', color: 'danger', icon: mdiAlertCircleOutline },
    snoozed: { label: 'Snoozed', color: 'info', icon: mdiBellSleepOutline },
    off: { label: 'Not watched', color: 'secondary', icon: mdiEyeOffOutline },
  };

  const status = $derived(store.status(person));
  const look = $derived(looks[status]);
</script>

<Badge size="small" color={look.color} leadingIcon={look.icon} class="whitespace-nowrap">
  {status === 'snoozed' ? `Until ${shortDate(person.snoozedUntil!)}` : look.label}
</Badge>
