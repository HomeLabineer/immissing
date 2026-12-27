<script lang="ts">
  import { links } from '#lib/about.ts';
  import { Button, HStack, Modal, ModalBody, ModalFooter, Text, toastManager } from '@immich/ui';
  import { mdiContentCopy, mdiOpenInNew } from '@mdi/js';

  type Props = { report: string; version: string; immichVersion: string; onClose: () => void };
  let { report, version, immichVersion, onClose }: Props = $props();

  let area = $state<HTMLTextAreaElement>();

  const issue = $derived(`${links.issues}/new?${new URLSearchParams({ template: 'problem.yml', version, immich: immichVersion })}`);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(report);
    } catch {
      // Browsers only offer the clipboard on https or localhost; the old way works everywhere
      area?.select();
      if (!document.execCommand('copy')) {
        toastManager.danger({ title: "Couldn't copy", description: 'The report is selected. Copy it with your keyboard.' });
        return;
      }
    }
    toastManager.success({ title: 'Report copied', description: 'Paste it into the issue.' });
  };
</script>

<Modal title="Diagnostics report" icon={false} size="large" {onClose}>
  <ModalBody>
    <Text size="small" class="mb-3">
      Names, email addresses, server addresses and keys are left out, and people are numbered. GitHub issues are public, so read it through before you post it. Nothing is sent from here.
    </Text>
    <textarea bind:this={area} readonly rows={18} aria-label="Diagnostics report" class="bg-subtle w-full resize-y overflow-auto rounded-xl p-4 font-mono text-xs whitespace-pre" value={report}></textarea>
  </ModalBody>
  <ModalFooter>
    <HStack fullWidth>
      <Button shape="round" color="secondary" fullWidth leadingIcon={mdiOpenInNew} href={issue} target="_blank" rel="noreferrer">Open an issue</Button>
      <Button shape="round" fullWidth leadingIcon={mdiContentCopy} onclick={copy}>Copy report</Button>
    </HStack>
  </ModalFooter>
</Modal>
