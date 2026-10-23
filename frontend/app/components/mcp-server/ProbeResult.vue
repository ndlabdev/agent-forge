<script setup lang="ts">
import type { McpProbeResponse, McpTestResponse } from '~/types/mcp-server'
import { MCP_FAILURE } from '~/utils/mcp'

/** What a check found, step by step: reached it → it speaks MCP → it took
 * the sign-in → its tools — so a failure says where it stopped. */
const props = defineProps<{ result: McpProbeResponse | McpTestResponse }>()

type Step = { label: string, state: 'ok' | 'failed' | 'skipped', detail?: string }

// Where each failure stops it (a refused sign-in says nothing yet about MCP).
const FAILED_AT: Record<string, number> = { unreachable: 0, blocked: 0, timeout: 0, not_mcp: 1, protocol: 1, too_large: 1, auth: 2 }

const steps = computed<Step[]>(() => {
  const r = props.result
  const failedAt = r.connected ? 4 : FAILED_AT[r.reason ?? 'protocol'] ?? 1
  const state = (i: number): Step['state'] => i === failedAt ? 'failed' : i < failedAt && !(failedAt === 2 && i === 1) ? 'ok' : 'skipped'
  return [
    { label: 'Reached the server', state: state(0) },
    { label: 'It speaks MCP', state: state(1), detail: r.connected && r.protocol_version ? `protocol ${r.protocol_version}` : undefined },
    { label: 'It accepted the sign-in', state: state(2) },
    {
      label: r.connected ? `${r.tools_count ?? 0} tool${r.tools_count === 1 ? '' : 's'} found` : 'Its tools',
      state: state(3),
      detail: r.connected && r.elapsed_ms != null ? `in ${r.elapsed_ms < 1000 ? `${r.elapsed_ms} ms` : `${(r.elapsed_ms / 1000).toFixed(1)} s`}` : undefined
    }
  ]
})

const ICON = { ok: 'i-lucide-circle-check', failed: 'i-lucide-circle-x', skipped: 'i-lucide-circle-dashed' }
const COLOR = { ok: 'text-success-700 dark:text-success-300', failed: 'text-error-700 dark:text-error-300', skipped: 'text-toned' }
</script>

<template>
  <div
    class="rounded-xl border p-3 space-y-2"
    :class="result.connected ? 'border-success/40 bg-success/5' : 'border-error/40 bg-error/5'"
    role="status"
    data-testid="mcp-probe-result"
  >
    <ol class="space-y-1">
      <li
        v-for="s in steps"
        :key="s.label"
        class="flex items-center gap-2 text-sm"
        :class="s.state === 'skipped' ? 'text-toned' : ''"
      >
        <UIcon
          :name="ICON[s.state]"
          class="size-4 shrink-0"
          :class="COLOR[s.state]"
        />
        <span>{{ s.label }}</span>
        <span class="sr-only">— {{ s.state === 'ok' ? 'yes' : s.state === 'failed' ? 'failed' : 'not checked' }}</span>
        <span
          v-if="s.detail"
          class="text-xs text-toned"
        >· {{ s.detail }}</span>
      </li>
    </ol>
    <p
      v-if="!result.connected"
      class="text-sm text-error-700 dark:text-error-300"
    >
      {{ MCP_FAILURE[result.reason ?? 'protocol'] ?? result.error }}
    </p>
    <p
      v-if="!result.connected && result.error && result.error !== MCP_FAILURE[result.reason ?? 'protocol']"
      class="text-xs text-toned wrap-break-word"
    >
      {{ result.error }}
    </p>
  </div>
</template>
