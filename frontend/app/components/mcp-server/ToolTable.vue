<script setup lang="ts">
import type { McpServerToolOut, McpUsage } from '~/types/mcp-server'
import { useToggleMcpToolMutation } from '~/queries/useMcpServers'
import { getErrorMessage } from '~/utils/error'
import { MCP_RISK } from '~/utils/mcp'

/** A server's tools (docs/MCP_SERVERS_PLAN.md §8.4): turn each on or off,
 * whether agents ask before running it, its description and parameters. A
 * tool reaches agents only approved and on; turning on a changed tool, or
 * one with warnings, goes through a review first. */
const props = defineProps<{ tools: McpServerToolOut[], serverId: string, canManage: boolean, usage?: McpUsage['tools'] }>()
const usageOf = computed(() => new Map((props.usage ?? []).map(u => [u.id, u])))

const toggle = useToggleMcpToolMutation(() => props.serverId)
const toast = useToast()
const busy = ref<string | null>(null)
const opened = ref(new Set<string>())
const reviewing = ref<McpServerToolOut | null>(null)

const STATE_ORDER = { changed: 0, new: 1, approved: 2, gone: 3 } as const
const sorted = computed(() => [...props.tools].sort((a, b) =>
  STATE_ORDER[a.state ?? 'approved'] - STATE_ORDER[b.state ?? 'approved'] || a.name.localeCompare(b.name)))
// Wanted on, held back: these are what someone has to look at.
const waiting = computed(() => props.tools.filter(t => t.state === 'changed' && t.is_enabled))
const onCount = computed(() => props.tools.filter(t => t.state === 'approved' && t.is_enabled).length)
const offered = computed(() => props.tools.filter(t => t.state !== 'gone').length)

const isOn = (t: McpServerToolOut) => t.state === 'approved' && t.is_enabled

async function send(tool: McpServerToolOut, body: { isEnabled?: boolean, askBefore?: boolean }) {
  busy.value = tool.id
  try {
    await toggle.mutateAsync({ toolId: tool.id, ...body })
    return true
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t change it', description: getErrorMessage(err, ''), color: 'error' })
    return false
  } finally {
    busy.value = null
  }
}

function onSwitch(tool: McpServerToolOut, on: boolean) {
  if (on && (tool.state === 'changed' || tool.flags?.length)) {
    reviewing.value = tool
    return
  }
  send(tool, { isEnabled: on })
}

async function approve() {
  if (reviewing.value && await send(reviewing.value, { isEnabled: true })) reviewing.value = null
}
async function keepOff() {
  const t = reviewing.value
  if (!t) return
  if (t.is_enabled && !(await send(t, { isEnabled: false }))) return
  reviewing.value = null
}
function open(id: string) {
  const next = new Set(opened.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  opened.value = next
}
</script>

<template>
  <div
    class="space-y-4"
    data-testid="mcp-tool-table"
  >
    <div
      v-if="waiting.length"
      class="rounded-xl border border-warning/50 bg-warning/5 p-3 space-y-2"
      role="status"
      data-testid="mcp-changed-banner"
    >
      <p class="text-sm font-medium">
        {{ waiting.length }} tool{{ waiting.length === 1 ? '' : 's' }} changed since {{ waiting.length === 1 ? 'it was' : 'they were' }} approved — off until reviewed
      </p>
      <ul class="space-y-1">
        <li
          v-for="t in waiting"
          :key="t.id"
          class="flex flex-wrap items-center gap-2 text-sm"
        >
          <span class="font-mono">{{ t.name }}</span>
          <UButton
            v-if="canManage"
            size="xs"
            label="Review"
            :aria-label="`Review the change to ${t.name}`"
            @click="reviewing = t"
          />
        </li>
      </ul>
    </div>

    <p class="text-sm text-toned">
      {{ onCount }} of {{ offered }} tool{{ offered === 1 ? '' : 's' }} on. Only tools that are on reach your agents.
    </p>

    <UEmpty
      v-if="!tools.length"
      icon="i-lucide-wrench"
      title="No tools yet"
      description="Check the server to see its tools."
    />

    <ul
      v-else
      class="divide-y divide-default rounded-xl border border-default"
    >
      <li
        v-for="t in sorted"
        :key="t.id"
        class="p-3 space-y-2"
        :class="t.state === 'changed' ? 'bg-warning/5' : t.state === 'gone' ? 'opacity-80' : ''"
        data-testid="mcp-tool-row"
      >
        <div class="flex flex-wrap sm:flex-nowrap items-start gap-3">
          <USwitch
            :model-value="isOn(t)"
            :loading="busy === t.id"
            :disabled="!canManage || t.state === 'gone' || busy === t.id"
            :aria-label="isOn(t) ? `Turn off ${t.name}` : `Turn on ${t.name}`"
            class="mt-0.5"
            @update:model-value="(v: boolean) => onSwitch(t, v)"
          />
          <div class="flex-1 min-w-0 space-y-1">
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="text-sm font-medium font-mono wrap-break-word">{{ t.name }}</span>
              <span
                v-if="t.title && t.title !== t.name"
                class="text-sm text-toned"
              >{{ t.title }}</span>
              <UBadge
                v-if="t.risk"
                :color="MCP_RISK[t.risk].color"
                variant="outline"
                size="md"
                :title="MCP_RISK[t.risk].hint"
              >
                {{ MCP_RISK[t.risk].label }}
              </UBadge>
              <UBadge
                v-if="t.state === 'new'"
                color="neutral"
                variant="outline"
                size="md"
              >
                New
              </UBadge>
              <UBadge
                v-else-if="t.state === 'changed'"
                color="warning"
                variant="outline"
                size="md"
              >
                Changed{{ t.is_enabled ? ' — held back' : ' — off' }}
              </UBadge>
              <UBadge
                v-else-if="t.state === 'gone'"
                color="neutral"
                variant="outline"
                size="md"
              >
                No longer on the server
              </UBadge>
              <UIcon
                v-if="t.flags?.length"
                name="i-lucide-triangle-alert"
                class="size-4 text-warning-700 dark:text-warning-300"
                :aria-label="`${t.flags.length} warning${t.flags.length === 1 ? '' : 's'}`"
              />
            </div>
            <p
              v-if="usageOf.get(t.id)?.used_by || usageOf.get(t.id)?.calls"
              class="text-xs text-toned tabular-nums"
            >
              Used by {{ usageOf.get(t.id)!.used_by }} agent{{ usageOf.get(t.id)!.used_by === 1 ? '' : 's' }} · {{ usageOf.get(t.id)!.calls }} call{{ usageOf.get(t.id)!.calls === 1 ? '' : 's' }} in 30 days<template v-if="usageOf.get(t.id)!.errors">
                · {{ usageOf.get(t.id)!.errors }} failed
              </template>
            </p>
            <p
              v-if="t.description && !opened.has(t.id)"
              class="text-xs text-toned line-clamp-2 wrap-break-word"
            >
              {{ t.description }}
            </p>
            <UButton
              size="xs"
              color="neutral"
              variant="link"
              class="px-0"
              :label="opened.has(t.id) ? 'Hide details' : 'Details'"
              :aria-expanded="opened.has(t.id)"
              :aria-label="`${opened.has(t.id) ? 'Hide' : 'Show'} details of ${t.name}`"
              @click="open(t.id)"
            />
            <div
              v-if="opened.has(t.id)"
              class="space-y-2"
            >
              <p class="text-xs whitespace-pre-wrap wrap-break-word rounded-md bg-elevated/50 p-2 max-h-72 overflow-auto">
                {{ t.description || 'No description.' }}
              </p>
              <McpServerToolFlags :flags="t.flags ?? []" />
              <McpServerToolParams :schema="t.input_schema" />
            </div>
          </div>
          <div
            v-if="t.state !== 'gone'"
            class="w-full sm:w-auto sm:shrink-0 pl-12 sm:pl-0"
          >
            <USwitch
              v-if="canManage"
              :model-value="t.ask_before !== false"
              size="sm"
              label="Ask before"
              :description="t.ask_before !== false ? 'Agents ask first' : 'Runs without asking'"
              :disabled="busy === t.id"
              :aria-label="`Ask before running ${t.name}`"
              @update:model-value="(v: boolean) => send(t, { askBefore: v })"
            />
            <span
              v-else
              class="text-xs text-toned"
            >{{ t.ask_before !== false ? 'Agents ask first' : 'Runs without asking' }}</span>
          </div>
        </div>
      </li>
    </ul>

    <McpServerToolReviewModal
      :tool="reviewing"
      :loading="!!reviewing && busy === reviewing.id"
      @approve="approve"
      @keep-off="keepOff"
      @close="reviewing = null"
    />
  </div>
</template>
