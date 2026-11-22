<script setup lang="ts">
import type { ToolOut } from '~/types/tool'
import { MAX_AGENT_TOOLS, MANY_TOOLS_HINT_FROM, TOOL_CATEGORY_LABELS, TOOLS_ACTING_OUTSIDE, TOOLS_WITH_EXTRA_CREDITS } from '~/utils/constants'
import { MCP_RISK, mcpUnavailable } from '~/utils/mcp'

// The agent's tools: the ones it has, as chips — and, on demand, everything
// it could have, searchable and grouped. (The whole catalogue as one list of
// cards pushed the rest of the form off the screen.)
const selected = defineModel<string[]>({ required: true })

const props = defineProps<{
  /** Whose agent this is: an organization's agent uses its custom / MCP
   *  tools, a personal agent yours (backend core/org_scope). */
  scope: 'personal' | 'org'
  /** The organization of the agent being edited (its tools, whichever one is selected in the app). */
  orgId?: string | null
  orgName?: string | null
}>()

const { tools: allTools } = useToolMaps(() => props.orgId)
// Built-in tools: any agent. Custom and MCP tools: only those of the agent's scope.
const tools = computed(() => allTools.value.filter(tool => !tool.scope || tool.scope === props.scope))

const browsing = ref(false)
const search = ref('')

const byName = computed(() => new Map(tools.value.map(tool => [tool.name, tool])))
const chosen = computed(() => new Set(selected.value))
const atLimit = computed(() => selected.value.length >= MAX_AGENT_TOOLS)

function groupOf(tool: ToolOut): string {
  // An app connected from the Apps page goes by the app (docs/CONNECTIONS_PLAN.md U2).
  if (tool.is_mcp && tool.mcp_app_key) return `Apps · ${tool.mcp_server_name ?? tool.mcp_app_key}`
  if (tool.is_mcp) return tool.mcp_server_name ? `MCP · ${tool.mcp_server_name}` : 'MCP servers'
  if (tool.is_custom) return props.scope === 'org' ? `${props.orgName ?? 'Organization'}'s custom tools` : 'Your custom tools'
  return TOOL_CATEGORY_LABELS[tool.category] ?? tool.category
}

// Built-in groups in the order of TOOL_CATEGORY_LABELS, then the owner's own tools.
function rankOf(tool: ToolOut): number {
  if (tool.is_mcp && tool.mcp_app_key) return 98
  if (tool.is_mcp) return 101
  if (tool.is_custom) return 100
  const index = Object.keys(TOOL_CATEGORY_LABELS).indexOf(tool.category)
  return index === -1 ? 99 : index
}

const groups = computed(() => {
  const query = search.value.trim().toLowerCase()
  const matching = query
    ? tools.value.filter(tool => `${tool.display_name} ${tool.name} ${tool.description}`.toLowerCase().includes(query))
    : tools.value
  const found = new Map<string, { label: string, rank: number, tools: ToolOut[], serverError: boolean, app: boolean }>()
  for (const tool of matching) {
    const label = groupOf(tool)
    const group = found.get(label) ?? { label, rank: rankOf(tool), tools: [], serverError: false, app: !!tool.mcp_app_key }
    group.tools.push(tool)
    group.serverError ||= !!tool.mcp_server_error
    found.set(label, group)
  }
  return [...found.values()].sort((a, b) => a.rank - b.rank || a.label.localeCompare(b.label))
})

// A tool the list doesn't have: why (an MCP tool's server, a custom tool deleted…).
const missing = computed(() => tools.value.length
  ? selected.value.filter(n => !byName.value.has(n))
  : [])
const { data: toolStatus } = useToolStatusQuery(missing, () => props.orgId)
const why = computed(() => new Map((toolStatus.value?.data ?? []).map(s => [s.name, s])))

// What the agent has, in the order it was chosen. A tool that no longer
// exists stays visible so it can be removed.
const chips = computed(() => selected.value.map((name) => {
  const tool = byName.value.get(name)
  const gone = !tool && tools.value.length > 0
  const status = why.value.get(name)
  return {
    name,
    label: tool?.display_name ?? (status?.tool ? `${status.tool}${status.server_name ? ` · ${status.server_name}` : ''}` : name),
    missing: gone,
    reason: gone ? mcpUnavailable(status) : null
  }
}))

const riskOf = (tool: ToolOut) => (tool.risk ?? tool.mcp_risk ?? null) as keyof typeof MCP_RISK | null

// An app's actions, all at once (as many as the limit leaves room for).
function addAll(group: { tools: ToolOut[] }) {
  const room = MAX_AGENT_TOOLS - selected.value.length
  const adding = group.tools.map(t => t.name).filter(n => !chosen.value.has(n)).slice(0, Math.max(0, room))
  selected.value = [...selected.value, ...adding]
}

// Connecting an app leaves this page: the Apps page offers the way back.
const route = useRoute()
const appsLink = computed(() => `/apps?return=${encodeURIComponent(route.fullPath)}`)

function toggle(name: string) {
  if (chosen.value.has(name)) {
    selected.value = selected.value.filter(n => n !== name)
  } else if (!atLimit.value) {
    selected.value = [...selected.value, name]
  }
}
</script>

<template>
  <div
    class="primary-aa space-y-3"
    data-testid="tool-picker"
  >
    <div class="flex flex-wrap items-center gap-1.5">
      <span
        v-if="!chips.length"
        class="text-sm text-muted"
      >
        No tools — the agent answers from the model alone.
      </span>
      <span
        v-for="chip in chips"
        :key="chip.name"
        class="inline-flex items-center gap-1 rounded-md border pl-2 pr-1 py-0.5 text-xs font-medium"
        :class="chip.missing ? 'border-error/40 text-error-700 dark:text-error-300' : 'border-default bg-elevated/50'"
        :title="chip.reason ?? undefined"
        data-testid="tool-chip"
      >
        {{ chip.label }}
        <span
          v-if="chip.missing"
          class="font-normal"
        >— Unavailable: {{ chip.reason }}</span>
        <button
          type="button"
          class="rounded p-0.5 text-muted hover:text-default hover:bg-accented transition-colors"
          :aria-label="`Remove ${chip.label}`"
          @click="toggle(chip.name)"
        >
          <UIcon
            name="i-lucide-x"
            class="size-3 block"
          />
        </button>
      </span>
    </div>

    <div class="flex items-center gap-3">
      <UButton
        type="button"
        size="xs"
        color="neutral"
        variant="outline"
        :icon="browsing ? 'i-lucide-chevron-up' : 'i-lucide-plus'"
        :aria-expanded="browsing"
        @click="browsing = !browsing"
      >
        {{ browsing ? 'Done' : 'Add tools' }}
      </UButton>
      <span
        class="text-xs tabular-nums"
        :class="atLimit ? 'text-warning font-medium' : 'text-muted'"
        data-testid="tool-count"
      >
        {{ selected.length }}/{{ MAX_AGENT_TOOLS }} selected
      </span>
    </div>

    <p
      v-if="selected.length >= MANY_TOOLS_HINT_FROM"
      class="text-xs text-muted"
      data-testid="tool-many-hint"
    >
      Every tool is described to the model on each call, so more tools cost more tokens per run and make a wrong pick more likely. Keep the ones this agent needs.
    </p>

    <div
      v-if="browsing"
      class="rounded-lg border border-default"
    >
      <div class="p-2 border-b border-default">
        <UInput
          v-model="search"
          icon="i-lucide-search"
          placeholder="Search tools…"
          size="sm"
          class="w-full"
          aria-label="Search tools"
        />
      </div>

      <div class="max-h-80 overflow-y-auto p-2 space-y-3">
        <p
          v-if="!groups.length"
          class="text-sm text-muted text-center py-4"
        >
          No tool matches “{{ search }}”.
        </p>
        <div
          v-for="group in groups"
          :key="group.label"
        >
          <div class="flex items-center gap-2 px-1 pb-1">
            <p class="flex-1 text-xs font-semibold uppercase tracking-wide text-toned">
              {{ group.label }}
            </p>
            <UButton
              v-if="group.app && group.tools.some(t => !chosen.has(t.name)) && !atLimit"
              type="button"
              size="xs"
              color="neutral"
              variant="link"
              :label="`Add all ${group.tools.length}`"
              @click="addAll(group)"
            />
          </div>
          <p
            v-if="group.serverError"
            class="px-1 pb-1 text-xs text-error-700 dark:text-error-300"
          >
            Error — its last check failed; runs may not reach these tools.
          </p>
          <!-- A native checkbox: inside the agent's form, UCheckbox puts a
               hidden input inside its button (axe nested-interactive). -->
          <label
            v-for="tool in group.tools"
            :key="tool.name"
            class="flex items-start gap-2.5 rounded-md px-2 py-1.5"
            :class="!chosen.has(tool.name) && atLimit ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer hover:bg-elevated/60'"
          >
            <input
              type="checkbox"
              class="mt-1 size-4 shrink-0 rounded accent-(--ui-primary) cursor-[inherit]"
              :checked="chosen.has(tool.name)"
              :disabled="!chosen.has(tool.name) && atLimit"
              :aria-label="tool.display_name"
              @change="toggle(tool.name)"
            >
            <span class="min-w-0 flex-1">
              <span class="flex flex-wrap items-center gap-1.5">
                <span class="text-sm font-medium">{{ tool.mcp_tool_name ?? tool.display_name }}</span>
                <UBadge
                  v-if="TOOLS_ACTING_OUTSIDE.has(tool.name) || tool.acts_outside"
                  size="md"
                  color="warning"
                  variant="outline"
                  title="It changes or sends something outside this app: an email, a request, a file, a commit…"
                >
                  Acts outside
                </UBadge>
                <UBadge
                  v-if="riskOf(tool)"
                  size="md"
                  :color="MCP_RISK[riskOf(tool)!].color"
                  variant="outline"
                  :title="MCP_RISK[riskOf(tool)!].hint"
                >
                  {{ MCP_RISK[riskOf(tool)!].label }}
                </UBadge>
                <UBadge
                  v-if="TOOLS_WITH_EXTRA_CREDITS.has(tool.name)"
                  size="md"
                  color="info"
                  variant="outline"
                  title="Each use is charged on top of the run"
                >
                  Extra credits
                </UBadge>
              </span>
              <span
                class="text-xs text-toned line-clamp-1"
                :title="tool.description"
              >{{ tool.description }}</span>
              <span
                v-if="(tool.is_mcp || tool.is_custom) && tool.asks_before && chosen.has(tool.name)"
                class="block text-xs text-toned"
              >Asks before running (set {{ tool.mcp_app_key ? 'in Apps' : tool.is_mcp ? 'on the server' : 'on the tool' }})</span>
            </span>
          </label>
        </div>
      </div>

      <p class="px-3 py-2 border-t border-default text-xs text-toned">
        Work in another app — HubSpot, Linear, Notion…?
        <ULink
          :to="appsLink"
          class="font-medium text-primary"
        >Connect it in Apps</ULink>
      </p>
      <p
        v-if="atLimit"
        class="px-3 py-2 border-t border-default text-xs text-warning"
      >
        An agent can have up to {{ MAX_AGENT_TOOLS }} tools. Remove one to add another.
      </p>
    </div>
  </div>
</template>
