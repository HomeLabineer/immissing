<script lang="ts">
  import { channelDefs, type FieldDef } from '#lib/channels.ts';
  import type { Channel } from '#lib/types.ts';
  import { Field, Input, Label, PasswordInput, Select } from '@immich/ui';

  let { channel = $bindable() }: { channel: Channel } = $props();
  const def = $derived(channelDefs[channel.type]);
</script>

{#snippet input(field: FieldDef, get: () => string, set: (value: string) => void, saved: boolean)}
  {#if field.options}
    <div class="flex flex-col gap-1" role="group" aria-label={field.label}>
      <Label label={field.label} size="small" />
      <Select options={field.options} bind:value={get, (value) => set(value ?? '')} />
    </div>
  {:else}
    <Field label={field.optional ? `${field.label} (optional)` : field.label} description={field.description}>
      {#if field.secret}
        <PasswordInput bind:value={get, (value) => set(value ?? '')} placeholder={saved ? 'Saved. Type to replace' : field.placeholder} autocomplete="off" />
      {:else}
        <Input bind:value={get, (value) => set(value ?? '')} placeholder={field.placeholder} />
      {/if}
    </Field>
  {/if}
{/snippet}

<Field label="Name"><Input bind:value={channel.name} /></Field>
{#each def.fields as field (field.key)}
  {@render input(field, () => channel.config[field.key] ?? '', (value) => (channel.config[field.key] = value), !!channel.saved?.includes(field.key))}
{/each}
{#if def.admin}
  {#if def.fields.length > 0}<hr />{/if}
  {@render input(def.admin, () => channel.adminAddress, (value) => (channel.adminAddress = value), !!channel.saved?.includes('admin'))}
{/if}
