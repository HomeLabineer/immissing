<script lang="ts">
  import { Heading, Text } from '@immich/ui';
  import type { Snippet } from 'svelte';

  type Props = { title: string; description?: string; actions?: Snippet };
  let { title, description, actions }: Props = $props();
</script>

<svelte:head><title>{title} · immissing</title></svelte:head>

<div class="mb-6 flex flex-wrap items-center justify-between gap-3">
  <div class="flex flex-col gap-1.5">
    <Heading tag="h1" size="medium" fontWeight="semi-bold">{title}</Heading>
    {#if description}<Text color="muted" size="small">{description}</Text>{/if}
  </div>
  {@render actions?.()}
</div>
