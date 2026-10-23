<script setup lang="ts">
import type { McpServerToolOut } from '~/types/mcp-server'
import { lineDiff } from '~/utils/lineDiff'
import { MCP_RISK } from '~/utils/mcp'

/** Before a tool reaches agents: a changed one against what was approved
 * (description, parameters, what it says it does), or one with warnings read
 * in full. Approve turns it on as it is now (docs/MCP_SERVERS_PLAN.md §8.4). */
const props = defineProps<{ tool: McpServerToolOut | null, loading?: boolean }>()
const emit = defineEmits<{ approve: [], keepOff: [], close: [] }>()

const before = computed(() => props.tool?.approved_definition ?? null)
const changed = computed(() => props.tool?.state === 'changed')
const json = (v: unknown) => JSON.stringify(v ?? {}, null, 2)

const sections = computed(() => {
  const t = props.tool
  const b = before.value
  if (!t || !b) return []
  const out: { label: string, lines: ReturnType<typeof lineDiff> }[] = []
  if ((b.title ?? '') !== (t.title ?? '')) out.push({ label: 'Title', lines: lineDiff(b.title ?? '', t.title ?? '') })
  if ((b.description ?? '') !== (t.description ?? '')) out.push({ label: 'Description', lines: lineDiff(b.description ?? '', t.description ?? '') })
  if (json(b.input_schema) !== json(t.input_schema)) out.push({ label: 'Parameters', lines: lineDiff(json(b.input_schema), json(t.input_schema)) })
  if (json(b.output_schema) !== json(t.output_schema)) out.push({ label: 'What it returns', lines: lineDiff(json(b.output_schema), json(t.output_schema)) })
  return out
})

function riskOf(a: Record<string, unknown> | null | undefined) {
  const x = a ?? {}
  if (x.readOnlyHint) return MCP_RISK.read_only
  return x.destructiveHint === false ? MCP_RISK.writes : MCP_RISK.destructive
}
const riskChange = computed(() => {
  if (!props.tool || !before.value) return null
  const was = riskOf(before.value.annotations)
  const now = riskOf(props.tool.annotations)
  return was.label === now.label ? null : { was, now }
})
</script>

<template>
  <UModal
    :open="!!tool"
    :title="tool ? (changed ? `Review the change to ${tool.name}` : `Read ${tool.name} before turning it on`) : ''"
    :description="changed ? 'It changed since you approved it: it\'s off until you review it.' : 'Its description has warnings.'"
    :ui="{ content: 'sm:max-w-2xl' }"
    @update:open="(o: boolean) => { if (!o) emit('close') }"
  >
    <template #body>
      <div
        v-if="tool"
        class="space-y-4"
        data-testid="mcp-review"
      >
        <McpServerToolFlags :flags="tool.flags ?? []" />

        <template v-if="changed && before">
          <p
            v-if="!sections.length && !riskChange"
            class="text-sm text-toned"
          >
            Only what it says about itself changed (its annotations).
          </p>
          <section v-if="riskChange">
            <h3 class="text-sm font-medium">
              What it says it does
            </h3>
            <p class="mt-1 text-sm flex flex-wrap items-center gap-2">
              <UBadge
                :color="riskChange.was.color"
                variant="outline"
                size="md"
              >
                {{ riskChange.was.label }}
              </UBadge>
              <UIcon
                name="i-lucide-arrow-right"
                class="size-4"
                aria-label="now"
              />
              <UBadge
                :color="riskChange.now.color"
                variant="outline"
                size="md"
              >
                {{ riskChange.now.label }}
              </UBadge>
            </p>
          </section>
          <section
            v-for="s in sections"
            :key="s.label"
          >
            <h3 class="text-sm font-medium">
              {{ s.label }}
            </h3>
            <div
              class="mt-1 max-h-72 overflow-auto rounded-lg border border-default font-mono text-xs"
              tabindex="0"
              role="region"
              :aria-label="`Changes to the ${s.label.toLowerCase()}`"
            >
              <div
                v-for="(line, i) in s.lines"
                :key="i"
                class="whitespace-pre-wrap wrap-break-word px-3 py-0.5"
                :class="line.kind === 'added' ? 'bg-success/10 text-success-800 dark:text-success-200' : line.kind === 'removed' ? 'bg-error/10 text-error-800 dark:text-error-200 line-through' : 'text-toned'"
              >
                <span aria-hidden="true">{{ line.kind === 'added' ? '+ ' : line.kind === 'removed' ? '− ' : '  ' }}</span><span
                  class="sr-only"
                >{{ line.kind === 'added' ? 'Added: ' : line.kind === 'removed' ? 'Removed: ' : '' }}</span>{{ line.kind === 'fold' ? '…' : line.text }}
              </div>
            </div>
          </section>
        </template>

        <template v-else>
          <p
            v-if="changed"
            class="text-sm text-toned"
          >
            What was approved before wasn't kept, so here is the tool as it is now.
          </p>
          <section>
            <h3 class="text-sm font-medium">
              Description
            </h3>
            <p class="mt-1 text-xs whitespace-pre-wrap wrap-break-word rounded-md bg-elevated/50 p-2 max-h-72 overflow-auto">
              {{ tool.description || 'No description.' }}
            </p>
          </section>
          <McpServerToolParams :schema="tool.input_schema" />
        </template>
      </div>
    </template>
    <template #footer>
      <div class="flex flex-wrap justify-end gap-2 w-full">
        <UButton
          label="Keep it off"
          color="neutral"
          variant="outline"
          :disabled="loading"
          @click="emit('keepOff')"
        />
        <UButton
          :label="changed ? 'Approve change' : 'Turn on'"
          :loading="loading"
          @click="emit('approve')"
        />
      </div>
    </template>
  </UModal>
</template>
