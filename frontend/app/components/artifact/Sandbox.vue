<script setup lang="ts">
import { diagramDocument, htmlDocument, MAX_FRAME_HEIGHT, newNonce, SANDBOX_MESSAGE } from '~/utils/artifactSandbox'

// Runs a diagram or an HTML artifact in an isolated frame (see artifactSandbox.ts).
// The frame loads /af-sandbox — a loader with its own no-network policy (a srcdoc
// frame would inherit this page's CSP and block the content's inline scripts) —
// and receives the document once it says it's ready.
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
const frameKey = ref(0) // a new frame for new content
let nonce = newNonce()
let sent = false
let loads = 0

const doc = computed(() => {
  nonce = newNonce()
  return props.kind === 'diagram'
    ? diagramDocument(props.source, nonce, colorMode.value === 'dark')
    : htmlDocument(props.source, nonce)
})

watch(doc, () => {
  sent = false
  loads = 0
  blocked.value = false
  frameKey.value += 1
})

// The loader is the first load and writing the content in may fire a second;
// any later load means the content navigated the frame away — remove it.
function onLoad() {
  loads += 1
  if (loads > (sent ? 2 : 1)) blocked.value = true
}

function onMessage(e: MessageEvent) {
  const win = frame.value?.contentWindow
  if (!win || e.source !== win) return
  const d = e.data as { type?: unknown, nonce?: unknown, height?: unknown, svg?: unknown }
  if (!d || typeof d !== 'object') return
  if (d.type === 'af-sandbox-ready') {
    if (!sent) {
      sent = true
      win.postMessage({ type: 'af-sandbox-render', html: doc.value }, '*')
    }
    return
  }
  if (d.type !== SANDBOX_MESSAGE || d.nonce !== nonce) return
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
    :key="frameKey"
    ref="frame"
    src="/af-sandbox"
    sandbox="allow-scripts"
    referrerpolicy="no-referrer"
    :title="title"
    class="block w-full rounded-md bg-transparent"
    :style="{ height: `${height}px` }"
    @load="onLoad"
  />
</template>
