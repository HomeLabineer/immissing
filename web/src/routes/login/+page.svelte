<script lang="ts">
  import { goto } from '$app/navigation';
  import { api } from '#lib/api.ts';
  import Brand from '#lib/components/Brand.svelte';
  import { demo } from '#lib/store.svelte.ts';
  import { Alert, Button, Card, CardBody, Field, Input, PasswordInput, Text } from '@immich/ui';

  let username = $state('');
  let password = $state('');
  let error = $state('');
  let busy = $state(false);

  const signIn = async (event: SubmitEvent) => {
    event.preventDefault();
    if (demo) {
      return void goto('/users');
    }
    busy = true;
    error = '';
    try {
      await api.post('/api/login', { username, password });
      password = '';
      await goto('/users');
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      busy = false;
    }
  };
</script>

<svelte:head><title>Sign in · immissing</title></svelte:head>

<main class="flex min-h-dvh flex-col items-center justify-center gap-6 p-4">
  <Brand size="large" />
  <Card class="max-w-md">
    <CardBody class="p-6">
      <form class="flex flex-col gap-5" onsubmit={signIn}>
        {#if error}<Alert color="danger" size="small" title={error} />{/if}
        <Field label="Username" required><Input bind:value={username} autocomplete="username" /></Field>
        <Field label="Password" required><PasswordInput bind:value={password} autocomplete="current-password" /></Field>
        <Button type="submit" shape="round" size="large" fullWidth loading={busy} disabled={busy}>Sign in</Button>
      </form>
    </CardBody>
  </Card>
  {#if demo}
    <Text size="small" color="muted">Preview: anything you type here works.</Text>
  {:else}
    <Text size="small" color="muted" class="max-w-md text-center">Forgot the password? Run <code>immissing reset-password</code> inside the container.</Text>
  {/if}
</main>
