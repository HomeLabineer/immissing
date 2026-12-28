<script lang="ts">
  import type { Duration, Rules, Unit } from '#lib/types.ts';
  import { Field, Input, NumberInput, Select, Switch, Text } from '@immich/ui';

  let { rules = $bindable() }: { rules: Rules } = $props();

  const units: { value: Unit; label: string }[] = [
    { value: 'hours', label: 'Hours' },
    { value: 'days', label: 'Days' },
    { value: 'weeks', label: 'Weeks' },
  ];
</script>

{#snippet duration(label: string, description: string, value: Duration)}
  <div class="flex flex-col gap-1">
    <div class="flex items-end gap-3">
      <Field {label} class="w-28 shrink-0 whitespace-nowrap">
        <NumberInput bind:value={value.amount} min={1} />
      </Field>
      <div class="w-32" role="group" aria-label="{label} unit">
        <Select options={units} bind:value={value.unit} />
      </div>
    </div>
    <Text size="small" color="muted">{description}</Text>
  </div>
{/snippet}

{@render duration('Alert after', 'How long someone can go without a new upload.', rules.alertAfter)}
{@render duration('Repeat every', 'Wait this long between reminders.', rules.repeatEvery)}

<div class="flex flex-col gap-1">
  <Field label="Stop after" class="w-28">
    <NumberInput bind:value={rules.maxRepeats} min={0} />
  </Field>
  <Text size="small" color="muted">Reminders per silence. Use 0 to keep going until uploads start again.</Text>
</div>

{@render duration('Follow up after reconnecting', 'When a phone is back in contact, wait this long for its first upload before saying that nothing has arrived. Backup may be waiting for Wi-Fi or a charger.', rules.backAfter)}

<Field label="Quiet hours" description="Hold messages overnight and send them in the morning.">
  <Switch bind:checked={rules.quietHours} />
</Field>
{#if rules.quietHours}
  <div class="flex items-end gap-3">
    <Field label="From" class="w-36"><Input type="time" bind:value={rules.quietFrom} /></Field>
    <Field label="To" class="w-36"><Input type="time" bind:value={rules.quietTo} /></Field>
  </div>
{/if}

<Field label="All clear" description="Send a message when uploads start again.">
  <Switch bind:checked={rules.allClear} />
</Field>

