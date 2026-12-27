<script lang="ts">
  import { Card, CardBody, CardDescription, CardFooter, CardHeader, CardTitle } from '@immich/ui';
  import type { Snippet } from 'svelte';

  type Props = { title: string; description?: string; children: Snippet; footer?: Snippet };
  let { title, description, children, footer }: Props = $props();
</script>

<Card>
  <CardHeader>
    <CardTitle tag="h2" size="tiny">{title}</CardTitle>
    {#if description}<CardDescription>{description}</CardDescription>{/if}
  </CardHeader>
  <CardBody class="overflow-visible">
    <div class="flex flex-col gap-5">{@render children()}</div>
  </CardBody>
  {#if footer}
    <CardFooter class="flex-wrap justify-end gap-2">{@render footer()}</CardFooter>
  {/if}
</Card>
