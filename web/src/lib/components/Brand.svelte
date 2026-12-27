<script lang="ts">
  type Props = { size?: 'small' | 'large' };
  let { size = 'small' }: Props = $props();
</script>

<span class="flex items-center gap-2.5">
  <img src="/icon.svg" alt="" class={size === 'large' ? 'size-12' : 'size-8'} />
  <span class="font-semibold tracking-tight {size === 'large' ? 'text-3xl' : 'text-xl'}">immissing</span>
</span>
