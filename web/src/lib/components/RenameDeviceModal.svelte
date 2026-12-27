<script lang="ts">
  import type { Device } from '#lib/types.ts';
  import { Button, Field, HStack, Input, Modal, ModalBody, ModalFooter } from '@immich/ui';

  type Props = { device: Device; onClose: (nickname?: string) => void };
  let { device, onClose }: Props = $props();

  // svelte-ignore state_referenced_locally
  let nickname = $state(device.nickname);

  const save = (event: SubmitEvent) => {
    event.preventDefault();
    onClose(nickname.trim());
  };
</script>

<Modal title="Rename device" icon={false} size="small" onClose={() => onClose()}>
  <ModalBody>
    <form id="rename-device" onsubmit={save}>
      <Field label="Name" description="Only shown here. Leave it empty to use the name Immich gives.">
        <Input bind:value={nickname} placeholder={device.model} autocomplete="off" />
      </Field>
    </form>
  </ModalBody>
  <ModalFooter>
    <HStack fullWidth>
      <Button shape="round" color="secondary" fullWidth onclick={() => onClose()}>Cancel</Button>
      <Button shape="round" fullWidth type="submit" form="rename-device">Save</Button>
    </HStack>
  </ModalFooter>
</Modal>
