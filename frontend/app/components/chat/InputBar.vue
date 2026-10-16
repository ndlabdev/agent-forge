<script setup lang="ts">
import { useUserTier } from '~/composables/useUserTier'
import type { ResearchDepth } from '~/types/run'
import type { UserTier } from '~/utils/constants'

const props = defineProps<{
  disabled?: boolean
  placeholder?: string
  /** An agent with steps takes a text message only: no files, no Deep Research. */
  textOnly?: boolean
  /** The plan of the conversation's agent (its organization's, else yours). */
  tier?: UserTier | null
}>()

const emit = defineEmits<{
  send: [payload: { content: string, files: File[], research?: { depth: ResearchDepth, include_kb: boolean } }]
}>()

const { tier: ownTier } = useUserTier()
const userTier = computed<UserTier>(() => props.tier ?? ownTier.value)

const text = ref('')
const files = ref<File[]>([])
const showAttachments = ref(false)

// Deep Research turn: the report answers this message, using the
// conversation as context. Works from the web + KBs, so no attachments.
const research = ref(false)
const depth = ref<ResearchDepth>('quick')
const depthItems = computed(() => RESEARCH_DEPTHS.map(d => ({
  label: `${d.label} · ×${d.creditMultiplier}`,
  value: d.value,
  disabled: (TIER_ORDER[userTier.value] ?? 0) < (TIER_ORDER[d.minTier] ?? 0)
})))

watch(research, (on) => {
  if (on) {
    files.value = []
    showAttachments.value = false
  }
})

function onSend() {
  const trimmed = text.value.trim()
  if (!trimmed || props.disabled) return
  emit('send', research.value
    ? { content: trimmed, files: [], research: { depth: depth.value, include_kb: true } }
    : { content: trimmed, files: files.value })
  text.value = ''
  files.value = []
  showAttachments.value = false
  research.value = false
}

function onKeydown(e: KeyboardEvent) {
  // Enter sends (without shift); Shift+Enter inserts newline
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    onSend()
  }
}
</script>

<template>
  <div class="border-t border-default p-3 space-y-2">
    <CommonFileDropZone
      v-if="!research && (showAttachments || files.length > 0)"
      v-model:files="files"
      :tier="userTier"
    />

    <div
      v-if="research"
      class="flex items-center gap-2 text-xs text-teal-700 dark:text-teal-300"
    >
      <UIcon
        name="i-lucide-telescope"
        class="size-3.5"
      />
      Deep research — the reply will be a cited report built from the web and this agent's knowledge bases.
      <USelect
        v-model="depth"
        :items="depthItems"
        value-key="value"
        size="xs"
        class="w-40 ml-auto"
        aria-label="Research depth"
      />
    </div>

    <div class="flex gap-2 items-end">
      <UButton
        v-if="!research && !textOnly"
        :icon="showAttachments || files.length > 0 ? 'i-lucide-paperclip' : 'i-lucide-plus'"
        variant="ghost"
        color="neutral"
        size="md"
        :disabled="disabled"
        :aria-label="showAttachments ? 'Hide attachments' : 'Attach files'"
        @click="showAttachments = !showAttachments"
      />
      <UButton
        v-if="!textOnly"
        icon="i-lucide-telescope"
        :variant="research ? 'soft' : 'ghost'"
        :color="research ? 'primary' : 'neutral'"
        size="md"
        :disabled="disabled"
        :aria-pressed="research"
        :aria-label="research ? 'Turn off deep research' : 'Deep research for this message'"
        :title="research ? 'Deep research on' : 'Deep research'"
        @click="research = !research"
      />
      <UTextarea
        v-model="text"
        :rows="1"
        :maxrows="8"
        autoresize
        :placeholder="research ? 'What should the agent research? It can build on this conversation.' : (placeholder ?? 'Message the agent... (Shift+Enter for new line)')"
        :disabled="disabled"
        class="flex-1 min-w-0"
        @keydown="onKeydown"
      />
      <UButton
        icon="i-lucide-send"
        :loading="disabled"
        :disabled="!text.trim()"
        size="md"
        aria-label="Send message"
        @click="onSend"
      />
    </div>
  </div>
</template>
