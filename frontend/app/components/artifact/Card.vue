<script setup lang="ts">
import DOMPurify from 'isomorphic-dompurify'
import { renderMarkdown } from '~/composables/useMarkdown'
import type { Artifact, ChartSpec, TableSpec } from '~/types/artifact'
import { htmlDownload } from '~/utils/artifactSandbox'

const props = defineProps<{ artifact: Artifact }>()

// Earlier versions are fetched on demand; the latest comes with the list.
const selectedId = ref<string | null>(null)
const { data: versionRes } = useArtifactVersionQuery(selectedId)
const { data: historyRes } = useArtifactVersionQuery(computed(() =>
  props.artifact.latest_version > 1 ? props.artifact.id : null))
const a = computed<Artifact>(() =>
  (selectedId.value && versionRes.value?.data?.id === selectedId.value) ? versionRes.value.data : props.artifact)
watch(() => props.artifact.id, () => {
  selectedId.value = null
})
const versionItems = computed(() => (historyRes.value?.data?.versions ?? []).map(v => ({
  label: `Version ${v.version}${v.version === props.artifact.latest_version ? ' (latest)' : ''}`,
  value: v.id
})))

const ICON: Record<string, string> = {
  chart: 'i-lucide-chart-column',
  table: 'i-lucide-table',
  diagram: 'i-lucide-workflow',
  document: 'i-lucide-file-text',
  html: 'i-lucide-app-window'
}

const chart = computed(() => (a.value.type === 'chart' ? a.value.spec as ChartSpec : null))
const table = computed(() => (a.value.type === 'table' ? a.value.spec as TableSpec : null))
const code = computed(() => (a.value.type === 'diagram' ? (a.value.spec as { code: string }).code : ''))
const html = computed(() => (a.value.type === 'html' ? (a.value.spec as { html: string }).html : ''))
const docHtml = computed(() => (a.value.type === 'document'
  ? renderMarkdown(citationsToHtml((a.value.spec as { markdown: string }).markdown), { images: false })
  : ''))

// Chart data as a table — what "View data" and the CSV export show.
const chartTable = computed<TableSpec | null>(() => {
  const c = chart.value
  if (!c) return null
  return {
    columns: [{ label: c.x_label || 'Label', type: 'text', unit: '' },
      ...c.series.map(s => ({ label: s.name, type: 'number' as const, unit: c.unit }))],
    rows: c.labels.map((l, i) => [l, ...c.series.map(s => String(s.values[i] ?? ''))])
  }
})

const showData = ref(false)
const showSource = ref(false)
const running = ref(false)
watch(() => a.value.id, () => {
  running.value = false
})
const diagramSvg = ref('')
const chartEl = ref<HTMLElement | null>(null)

const check = computed(() => a.value.data_check)
const checkBadge = computed(() => {
  const c = check.value
  if (!c || c.status === 'no_numbers') return null
  if (c.status === 'verified') {
    return { color: 'success' as const, icon: 'i-lucide-shield-check', label: `${c.checked}/${c.checked} values found in sources` }
  }
  const missing = c.checked - c.grounded
  return {
    color: (c.status === 'unverified' ? 'error' : 'warning') as 'error' | 'warning',
    icon: 'i-lucide-shield-alert',
    label: `${missing} of ${c.checked} values not found in sources`
  }
})

const fileBase = computed(() => (a.value.title || 'artifact').replace(/[^\p{L}\p{N}\-_ ]+/gu, '').trim().slice(0, 60) || 'artifact')

function svgFromChart(): string {
  const svg = chartEl.value?.querySelector('svg')
  if (!svg) return ''
  const clone = svg.cloneNode(true) as SVGSVGElement
  clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg')
  return new XMLSerializer().serializeToString(clone)
}

// A diagram's SVG comes out of the sandbox — sanitize it before it becomes a file.
function safeSvg(svg: string): string {
  return DOMPurify.sanitize(svg, { USE_PROFILES: { svg: true, svgFilters: true, html: true }, ADD_TAGS: ['foreignObject'] })
}

const downloads = computed(() => {
  const items: { label: string, icon: string, onSelect: () => void }[] = []
  const t = a.value.type === 'chart' ? chartTable.value : table.value
  if (t) {
    items.push({ label: 'CSV', icon: 'i-lucide-file-spreadsheet', onSelect: () =>
      downloadText(toCsv(t.columns.map(c => c.unit && !c.label.includes(c.unit) ? `${c.label} (${c.unit})` : c.label), t.rows), `${fileBase.value}.csv`, 'text/csv') })
  }
  if (a.value.type === 'chart') {
    items.push({ label: 'SVG image', icon: 'i-lucide-image', onSelect: () => {
      const svg = svgFromChart()
      if (svg) downloadText(svg, `${fileBase.value}.svg`, 'image/svg+xml')
    } })
  }
  if (a.value.type === 'diagram') {
    if (diagramSvg.value) {
      items.push({ label: 'SVG image', icon: 'i-lucide-image', onSelect: () =>
        downloadText(safeSvg(diagramSvg.value), `${fileBase.value}.svg`, 'image/svg+xml') })
    }
    items.push({ label: 'Mermaid source (.mmd)', icon: 'i-lucide-code', onSelect: () => downloadText(code.value, `${fileBase.value}.mmd`) })
  }
  if (a.value.type === 'document') {
    items.push({ label: 'Markdown (.md)', icon: 'i-lucide-file-text', onSelect: () =>
      downloadText((a.value.spec as { markdown: string }).markdown, `${fileBase.value}.md`, 'text/markdown') })
  }
  if (a.value.type === 'html') {
    items.push({ label: 'HTML (.html)', icon: 'i-lucide-file-code', onSelect: () =>
      downloadText(htmlDownload(html.value), `${fileBase.value}.html`, 'text/html') })
  }
  return items
})
</script>

<template>
  <div class="rounded-xl border border-default bg-default overflow-hidden">
    <div class="flex flex-wrap items-center gap-2 px-3 py-2 border-b border-default">
      <UIcon
        :name="ICON[a.type] || 'i-lucide-box'"
        class="size-4 text-muted shrink-0"
      />
      <h4 class="text-sm font-medium truncate flex-1 min-w-[10rem]">
        {{ a.title }}
      </h4>
      <USelect
        v-if="versionItems.length > 1"
        :model-value="a.id"
        :items="versionItems"
        size="xs"
        class="w-36"
        @update:model-value="(v: string) => selectedId = v === artifact.id ? null : v"
      />
      <UTooltip
        v-if="checkBadge"
        :text="check?.missing?.length ? `Not found in this conversation's sources: ${check.missing.join(', ')}` : 'Every number was found in the task, the tool results or the cited sources of this conversation.'"
        :ui="{ content: 'max-w-sm h-auto', text: 'whitespace-normal' }"
      >
        <UBadge
          :color="checkBadge.color"
          variant="subtle"
          size="sm"
          :icon="checkBadge.icon"
        >
          {{ checkBadge.label }}
        </UBadge>
      </UTooltip>
      <UDropdownMenu
        v-if="downloads.length"
        :items="downloads"
      >
        <UButton
          size="xs"
          variant="ghost"
          color="neutral"
          icon="i-lucide-download"
          aria-label="Download"
        />
      </UDropdownMenu>
    </div>

    <div class="p-3 space-y-2">
      <UAlert
        v-if="check && (check.status === 'partial' || check.status === 'unverified')"
        :color="check.status === 'unverified' ? 'error' : 'warning'"
        variant="subtle"
        icon="i-lucide-shield-alert"
        :title="check.status === 'unverified' ? 'None of these values were found in the sources' : 'Some values were not found in the sources'"
        :description="`Check before relying on: ${check.missing.join(', ')}${check.missing.length >= 20 ? ', …' : ''}`"
        :ui="{ title: 'text-xs', description: 'text-xs' }"
      />
      <p
        v-for="(w, i) in a.warnings"
        :key="i"
        class="flex items-center gap-1.5 text-xs text-warning"
      >
        <UIcon
          name="i-lucide-triangle-alert"
          class="size-3.5 shrink-0"
        />
        {{ w }}
      </p>

      <!-- chart -->
      <template v-if="chart">
        <div ref="chartEl">
          <ArtifactChartView :spec="chart" />
        </div>
        <UButton
          size="xs"
          variant="link"
          color="neutral"
          :icon="showData ? 'i-lucide-chevron-up' : 'i-lucide-table'"
          class="px-0"
          @click="showData = !showData"
        >
          {{ showData ? 'Hide data' : 'View data' }}
        </UButton>
        <ArtifactTableView
          v-if="showData && chartTable"
          :spec="chartTable"
          max-height="16rem"
        />
      </template>

      <!-- table -->
      <ArtifactTableView
        v-else-if="table"
        :spec="table"
      />

      <!-- diagram: rendered in the sandbox -->
      <template v-else-if="a.type === 'diagram'">
        <ArtifactSandbox
          kind="diagram"
          :source="code"
          :title="a.title"
          @svg="diagramSvg = $event"
        />
        <UButton
          size="xs"
          variant="link"
          color="neutral"
          icon="i-lucide-code"
          class="px-0"
          @click="showSource = !showSource"
        >
          {{ showSource ? 'Hide source' : 'View source' }}
        </UButton>
        <pre
          v-if="showSource"
          class="max-h-64 overflow-auto rounded-md bg-muted/40 p-2 text-xs"
        >{{ code }}</pre>
      </template>

      <!-- document -->
      <!-- v-html: sanitized by renderMarkdown (DOMPurify allowlist, no images) -->
      <div
        v-else-if="a.type === 'document'"
        class="markdown-body text-sm max-h-[32rem] overflow-auto"
        v-html="docHtml"
      />

      <!-- html: runs only when asked, isolated, no network -->
      <template v-else-if="a.type === 'html'">
        <div class="rounded-md border border-dashed border-default">
          <div class="flex flex-wrap items-center gap-2 px-2.5 py-1.5 border-b border-dashed border-default text-xs text-muted">
            <UIcon
              name="i-lucide-shield"
              class="size-3.5"
            />
            <span class="flex-1">Agent-made page · runs isolated, without network access</span>
            <UButton
              v-if="!running"
              size="xs"
              icon="i-lucide-play"
              @click="running = true"
            >
              Run preview
            </UButton>
            <UButton
              v-else
              size="xs"
              color="neutral"
              variant="outline"
              icon="i-lucide-square"
              @click="running = false"
            >
              Stop
            </UButton>
          </div>
          <ArtifactSandbox
            v-if="running"
            kind="html"
            :source="html"
            :title="a.title"
          />
          <p
            v-else
            class="px-3 py-6 text-center text-xs text-muted"
          >
            Interactive page ({{ Math.ceil(html.length / 1024) }} KB). Run it to view.
          </p>
        </div>
        <UButton
          size="xs"
          variant="link"
          color="neutral"
          icon="i-lucide-code"
          class="px-0"
          @click="showSource = !showSource"
        >
          {{ showSource ? 'Hide source' : 'View source' }}
        </UButton>
        <pre
          v-if="showSource"
          class="max-h-64 overflow-auto rounded-md bg-muted/40 p-2 text-xs whitespace-pre-wrap"
        >{{ html }}</pre>
      </template>

      <p
        v-if="a.sources.length"
        class="text-[11px] text-muted"
      >
        Sources: <span class="font-mono text-primary">{{ a.sources.join(', ') }}</span>
      </p>
    </div>
  </div>
</template>
