<script setup lang="ts">
import type { McpProbeTool } from '~/types/mcp-server'
import { MCP_RISK } from '~/utils/mcp'

/** Step 3 of adding a server: its tools, all off — pick the ones to turn on.
 * A tool with warnings must be opened (read) before it can be picked. */
const props = defineProps<{ tools: McpProbeTool[] }>()
const selected = defineModel<string[]>({ required: true })

const opened = ref(new Set<string>())
const chosen = computed(() => new Set(selected.value))
const readOnly = computed(() => props.tools.filter(t => t.risk === 'read_only' && !t.flags.length))

function open(name: string) {
  const next = new Set(opened.value)
  if (next.has(name)) next.delete(name)
  else next.add(name)
  opened.value = next
}
function toggle(name: string, on: boolean) {
  selected.value = on ? [...new Set([...selected.value, name])] : selected.value.filter(n => n !== name)
}
function turnOnReadOnly() {
  selected.value = [...new Set([...selected.value, ...readOnly.value.map(t => t.name)])]
}
const locked = (t: McpProbeTool) => t.flags.length > 0 && !opened.value.has(t.name)
</script>

<template>
  <div
    class="space-y-3"
    data-testid="mcp-tool-choice"
  >
    <div class="flex flex-wrap items-center gap-3">
      <p class="text-sm flex-1 min-w-48">
        {{ tools.length }} tool{{ tools.length === 1 ? '' : 's' }} found — all start off. Turn on the ones your agents need.
      </p>
      <UButton
        v-if="readOnly.length"
        size="xs"
        color="neutral"
        variant="outline"
        :label="`Turn on read-only ones (${readOnly.length})`"
        @click="turnOnReadOnly"
      />
    </div>
    <p class="text-xs text-toned">
      Agents ask before running each of them. You can let a tool run without asking later, on the server's Tools tab.
    </p>
    <p
      v-if="!tools.length"
      class="text-sm text-toned"
    >
      It has no tools yet. You can add it anyway and check it again later.
    </p>
    <ul class="divide-y divide-default rounded-xl border border-default">
      <li
        v-for="t in tools"
        :key="t.name"
        class="p-3 space-y-2"
        :class="t.flags.length ? 'bg-warning/5' : ''"
      >
        <div class="flex items-start gap-3">
          <UCheckbox
            :model-value="chosen.has(t.name)"
            :disabled="locked(t)"
            :aria-label="`Turn on ${t.name}`"
            class="mt-0.5"
            @update:model-value="(v: boolean | 'indeterminate') => toggle(t.name, v === true)"
          />
          <div class="flex-1 min-w-0 space-y-1">
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="text-sm font-medium font-mono wrap-break-word">{{ t.name }}</span>
              <span
                v-if="t.title && t.title !== t.name"
                class="text-sm text-toned"
              >{{ t.title }}</span>
              <UBadge
                :color="MCP_RISK[t.risk].color"
                variant="outline"
                size="md"
                :title="MCP_RISK[t.risk].hint"
              >
                {{ MCP_RISK[t.risk].label }}
              </UBadge>
            </div>
            <p
              v-if="t.flags.length"
              class="text-xs text-warning-700 dark:text-warning-300 flex items-start gap-1"
            >
              <UIcon
                name="i-lucide-triangle-alert"
                class="size-3.5 mt-0.5 shrink-0"
              />
              Its description tells the model to do other things than this tool does. Read it before turning it on.
            </p>
            <p
              v-if="t.description && !opened.has(t.name)"
              class="text-xs text-toned line-clamp-2 wrap-break-word"
            >
              {{ t.description }}
            </p>
            <UButton
              size="xs"
              color="neutral"
              variant="link"
              class="px-0"
              :label="opened.has(t.name) ? 'Hide details' : t.flags.length ? 'Read it' : 'Details'"
              :aria-expanded="opened.has(t.name)"
              @click="open(t.name)"
            />
            <div
              v-if="opened.has(t.name)"
              class="space-y-2"
            >
              <p class="text-xs whitespace-pre-wrap wrap-break-word rounded-md bg-elevated/50 p-2">
                {{ t.description || 'No description.' }}
              </p>
              <McpServerToolFlags :flags="t.flags" />
              <McpServerToolParams
                v-if="t.input_schema"
                :schema="t.input_schema"
              />
              <p
                v-else
                class="text-xs text-toned"
              >
                Its parameters are shown once the server is added.
              </p>
            </div>
          </div>
        </div>
      </li>
    </ul>
  </div>
</template>
