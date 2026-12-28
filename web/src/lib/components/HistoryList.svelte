<script lang="ts">
  import { dateTime } from '#lib/format.ts';
  import { groupMessages, groupStatus, statusLooks, statusOf, title, type HistoryGroup } from '#lib/history.ts';
  import { Badge, Text } from '@immich/ui';

  let { groups }: { groups: HistoryGroup[] } = $props();

  /** Some of its messages went out and some failed */
  const partly = (group: HistoryGroup) => group.rows.some((row) => statusOf(row) === 'sent') && group.rows.some((row) => statusOf(row) === 'failed');
</script>

<ul class="divide-y rounded-2xl border">
  {#each groups as group (group.key)}
    {const texts = $derived(groupMessages(group))}
    {const overall = $derived(partly(group) ? { label: 'Partly sent', color: 'warning' as const } : statusLooks[groupStatus(group)])}
    <li class="grid grid-cols-[1fr_auto] gap-x-4 gap-y-2 p-4">
      <div class="min-w-0">
        <p class="font-medium break-words">{title(group)}</p>
        <Text size="small" color="muted">{dateTime(group.at)}</Text>
      </div>
      <Badge size="small" color={overall.color} class="self-start">{overall.label}</Badge>
      <ul class="col-span-2 flex flex-col gap-1">
        {#each group.rows as row (row.id)}
          {const look = $derived(statusLooks[statusOf(row)])}
          <li class="flex flex-wrap items-baseline gap-x-2 text-sm">
            <span class="font-medium {look.color === 'success' ? 'text-success' : look.color === 'danger' ? 'text-danger' : look.color === 'warning' ? 'text-warning' : 'text-gray-600 dark:text-gray-400'}">{look.label}</span>
            <span class="break-words">to {row.to}{row.channel ? ` by ${row.channel}` : ''}</span>
            {#if row.error}<span class="break-words text-gray-600 dark:text-gray-400">· {row.retrying ? `${row.error.replace(/\.+$/, '')}. Trying again soon` : row.error}</span>{/if}
          </li>
        {/each}
      </ul>
      {#if texts.length > 0}
        <details class="col-span-2 text-sm">
          <summary class="w-fit cursor-pointer text-primary">{texts.length === 1 ? 'Message' : `${texts.length} messages`}</summary>
          <div class="mt-2 flex flex-col gap-2">
            {#each texts as { message, to }, index (index)}
              <div class="bg-subtle rounded-xl p-4">
                {#if texts.length > 1}<p class="mb-2 break-words text-gray-600 dark:text-gray-400">To {to.join(', ')}</p>{/if}
                <p class="font-semibold break-words">{message.subject}</p>
                <p class="mt-2 break-words whitespace-pre-wrap">{message.body}</p>
              </div>
            {/each}
          </div>
        </details>
      {/if}
    </li>
  {/each}
</ul>
