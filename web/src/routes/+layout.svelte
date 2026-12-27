<script lang="ts">
  import '../app.css';
  import { logoManager, TooltipProvider } from '@immich/ui';

  let { children } = $props();

  // @immich/ui puts Immich's logo on dialogs by default. Always use our own.
  const own = { light: '/icon.svg', dark: '/icon.svg' };
  logoManager.setLogo({ stacked: own, unstacked: own, stacked_futo: own, icon: '/icon.svg' });
</script>

<TooltipProvider>
  {@render children()}
</TooltipProvider>
