<script setup lang="ts">
import { diagramDocument, htmlDocument, MAX_FRAME_HEIGHT, newNonce, SANDBOX_MESSAGE } from '~/utils/artifactSandbox'

// Runs a diagram or an HTML artifact in an isolated frame (see artifactSandbox.ts).
const props = defineProps<{
  kind: 'diagram' | 'html'
  source: string
  title: string
}>()
const emit = defineEmits<{ svg: [svg: string] }>()

const colorMode = useColorMode()
const frame = ref<HTMLIFrameElement | null>(null)
const height = ref(props.kind === 'diagram' ? 160 : 360)
const blocked = ref(false)
let nonce = newNonce()
let loads = 0

const srcdoc = computed(() => {
  nonce = newNonce()
  return props.kind === 'diagram'
    ? diagramDocument(props.source, nonce, colorMode.value === 'dark')
    : htmlDocument(props.source, nonce)
})

watch(srcdoc, () => {
  loads = 0
  blocked.value = false
})

// The first load is our document. Any later load means the content navigated
// the frame (location=…, a link) — possibly to a look-alike page: remove it.
function onLoad() {
  loads += 1
  if (loads > 1) blocked.value = true
}

function onMessage(e: MessageEvent) {
  if (!frame.value || e.source !== frame.value.contentWindow) return
  const d = e.data as { type?: unknown, nonce?: unknown, height?: unknown, svg?: unknown }
  if (!d || typeof d !== 'object' || d.type !== SANDBOX_MESSAGE || d.nonce !== nonce) return
  if (typeof d.height === 'number' && Number.isFinite(d.height)) {
    height.value = Math.min(Math.max(Math.round(d.height), 60), MAX_FRAME_HEIGHT)
  }
  if (props.kind === 'diagram' && typeof d.svg === 'string' && d.svg.length < 2_000_000) emit('svg', d.svg)
}

onMounted(() => window.addEventListener('message', onMessage))
onBeforeUnmount(() => window.removeEventListener('message', onMessage))
</script>

<template>
  <UAlert
    v-if="blocked"
    color="warning"
    variant="subtle"
    icon="i-lucide-shield-alert"
    title="This preview tried to navigate away and was stopped"
    description="Agent-made content can't open other pages here."
  />
  <!-- No allow-same-origin: the frame gets an opaque origin (no cookies, storage, parent DOM or API session). -->
  <iframe
    v-else
    ref="frame"
    :srcdoc="srcdoc"
    sandbox="allow-scripts"
    referrerpolicy="no-referrer"
    :title="title"
    class="block w-full rounded-md bg-transparent"
    :style="{ height: `${height}px` }"
    @load="onLoad"
  />
</template>
