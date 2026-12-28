<script lang="ts">
  import { Button, Field, Icon, Input, Link, PasswordInput, Text } from '@immich/ui';
  import { mdiAlertCircleOutline, mdiCheckCircleOutline } from '@mdi/js';

  type Props = {
    url: string;
    apiKey: string;
    checked?: boolean;
    /** A key is saved on the server, so the field can stay empty */
    keySaved?: boolean;
    /** The key comes from a Docker secret and can't be changed here */
    keyFromSecret?: boolean;
    /** The address comes from IMMICH_URL and can't be changed here */
    urlFromEnv?: boolean;
    /** Asks the server to try the connection. Missing in the demo. */
    onCheck?: (url: string, apiKey: string) => Promise<{ ok: boolean; message: string }>;
  };
  let { url = $bindable(), apiKey = $bindable(), checked = $bindable(false), keySaved = false, keyFromSecret = false, urlFromEnv = false, onCheck }: Props = $props();

  let result = $state<{ ok: boolean; message: string } | null>(null);
  let checking = $state(false);
  const canCheck = $derived(!!url.trim() && (!!apiKey || keySaved || keyFromSecret));

  const runCheck = async () => {
    if (!onCheck) {
      checked = true;
      result = { ok: true, message: 'Looks good (preview only)' };
      return;
    }
    checking = true;
    try {
      result = await onCheck(url.trim(), apiKey);
    } catch (error) {
      result = { ok: false, message: error instanceof Error ? error.message : String(error) };
    } finally {
      checking = false;
    }
    checked = result.ok;
  };

  const reads = ['Names and email addresses', 'Photo and video counts', 'External library counts', 'Which devices are signed in, and when each last connected'];
  const permissions = ['adminUser.read', 'server.statistics', 'library.read', 'library.statistics', 'adminSession.read'];
</script>

{#if urlFromEnv}
  <div>
    <Text size="small" fontWeight="medium">Immich address</Text>
    <Text class="break-all">{url}</Text>
    <Text size="small" color="muted">Locked. It comes from IMMICH_URL in the container's settings, so it's changed there.</Text>
  </div>
{:else}
  <Field label="Immich address"><Input type="url" bind:value={url} placeholder="https://photos.example.com" oninput={() => ((checked = false), (result = null))} /></Field>
{/if}
{#if keyFromSecret}
  <Text size="small">The API key comes from a Docker secret, so it's changed there.</Text>
{:else}
  <Field label="Admin API key" description={keySaved ? `Saved. Leave it empty to keep it.${urlFromEnv ? '' : ' For another address, paste the key again.'}` : 'Never shown again after saving.'}>
    <PasswordInput bind:value={apiKey} autocomplete="off" placeholder={keySaved ? 'Saved' : undefined} oninput={() => ((checked = false), (result = null))} />
  </Field>
{/if}
<details class="text-sm">
  <summary class="text-primary cursor-pointer">Which permissions does the key need?</summary>
  <div class="mt-2 flex flex-col gap-2">
    <p>
      In Immich, open <Link href="{url || 'https://photos.example.com'}/user-settings?isOpen=api-keys" target="_blank" rel="noreferrer">your API keys</Link>
      and pick only these:
    </p>
    <ul class="flex flex-wrap gap-1.5">
      {#each permissions as permission (permission)}<li class="rounded-lg border px-2 py-1 font-mono text-xs">{permission}</li>{/each}
    </ul>
    <p>They let immissing read these, and nothing else. It can't see photos or change anything.</p>
    <ul class="list-disc ps-5">{#each reads as item (item)}<li>{item}</li>{/each}</ul>
  </div>
</details>
<div class="flex flex-wrap items-center gap-3">
  <Button size="small" shape="round" variant="outline" disabled={!canCheck || checking} loading={checking} onclick={runCheck}>Check connection</Button>
  {#if result}
    <span class="flex items-center gap-1 text-sm {result.ok ? 'text-success' : 'text-danger'}" role="status">
      <Icon icon={result.ok ? mdiCheckCircleOutline : mdiAlertCircleOutline} size="1.1rem" class="shrink-0" aria-hidden />
      {result.message}
    </span>
  {/if}
</div>
