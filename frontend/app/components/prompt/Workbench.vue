<script setup lang="ts">
import type { PromptVariable } from '~/types/prompt'
import { lineDiff } from '~/utils/lineDiff'
import { fillPrompt, promptChecks } from '~/utils/promptLibrary'

/** Writing a prompt (docs/PROMPT_LIBRARY_PLAN.md §8.4): the text on the left,
 * Variables / Preview / Checks beside it (below it on a narrow screen). */
const props = defineProps<{
  /** What it started from (a new version: that version), for "Show changes". */
  base?: { content: string, label: string } | null
}>()
const content = defineModel<string>('content', { required: true })
const variables = defineModel<PromptVariable[]>('variables', { required: true })

const area = ref<{ textareaRef: HTMLTextAreaElement | null } | null>(null)
const side = ref<'variables' | 'preview' | 'checks'>('variables')
const showChanges = ref(false)

const checks = computed(() => promptChecks(content.value, variables.value))
const blocking = computed(() => checks.value.filter(c => c.level === 'block' && !c.ok))
const warnings = computed(() => checks.value.filter(c => c.level === 'warn' && !c.ok))
const tips = computed(() => checks.value.filter(c => c.level === 'tip'))
const sideItems = computed(() => [
  { label: `Variables (${variables.value.length})`, value: 'variables' },
  { label: 'Preview', value: 'preview' },
  { label: blocking.value.length ? `Checks (${blocking.value.length} to fix)` : 'Checks', value: 'checks' }
])
defineExpose({ blocking })

const diff = computed(() => showChanges.value && props.base ? lineDiff(props.base.content, content.value) : [])

function addVariables(names: string[]) {
  variables.value = [...variables.value, ...names.filter(n => !variables.value.some(v => v.name === n))
    .map(n => ({ name: n, required: false, default: null, description: null }))]
}
function removeVariables(names: string[]) {
  variables.value = variables.value.filter(v => !names.includes(v.name))
}

// Insert {{name}} where the cursor is.
function insert(name: string) {
  const el = area.value?.textareaRef
  const token = `{{${name}}}`
  if (!el) {
    content.value += token
    return
  }
  const start = el.selectionStart ?? content.value.length
  const end = el.selectionEnd ?? start
  content.value = content.value.slice(0, start) + token + content.value.slice(end)
  nextTick(() => {
    el.focus()
    el.setSelectionRange(start + token.length, start + token.length)
  })
}
const newName = ref('')
const insertItems = computed(() => [
  variables.value.filter(v => v.name).map(v => ({ label: v.name, icon: 'i-lucide-braces', onSelect: () => insert(v.name) })),
  [{ label: 'New variable…', icon: 'i-lucide-plus', onSelect: () => { askName.value = true } }]
])
const askName = ref(false)
function addAndInsert() {
  const name = newName.value.trim()
  if (!/^[a-zA-Z_][a-zA-Z0-9_]*$/.test(name) || name.toUpperCase().startsWith('SECRET_')) return
  addVariables([name])
  insert(name)
  newName.value = ''
  askName.value = false
}

// Preview values: each variable's default, or what is typed here.
const sample = ref<Record<string, string>>({})
const previewed = computed(() => {
  const vals: Record<string, string> = {}
  for (const v of variables.value) vals[v.name] = sample.value[v.name] || v.default || ''
  return fillPrompt(content.value, vals)
})
</script>

<template>
  <div class="grid grid-cols-1 lg:grid-cols-5 gap-5">
    <section class="lg:col-span-3 rounded-2xl border border-default bg-default p-4 space-y-3">
      <div class="flex flex-wrap items-center gap-2">
        <h2 class="text-base font-semibold mr-auto">
          Prompt
        </h2>
        <UDropdownMenu :items="insertItems">
          <UButton
            label="Insert variable"
            icon="i-lucide-braces"
            size="xs"
            color="neutral"
            variant="outline"
          />
        </UDropdownMenu>
        <USwitch
          v-if="base"
          v-model="showChanges"
          :label="`Show changes from ${base.label}`"
          size="sm"
        />
      </div>
      <UFormField
        name="content"
        label="Prompt text"
        :ui="{ label: 'sr-only' }"
      >
        <UTextarea
          ref="area"
          v-model="content"
          placeholder="You are … Write the instructions here. Put the parts that change from agent to agent in {{double_braces}}."
          :rows="16"
          autoresize
          :maxrows="40"
          class="w-full font-mono text-sm"
        />
      </UFormField>
      <p class="text-xs text-toned">
        {{ content.length.toLocaleString() }} characters · about {{ Math.ceil(content.length / 4).toLocaleString() }} tokens
      </p>
      <div
        v-if="showChanges && base"
        class="rounded-lg border border-default"
      >
        <p
          v-if="base.content === content"
          class="px-3 py-2 text-sm text-toned"
        >
          No change from {{ base.label }} yet.
        </p>
        <pre
          v-else
          class="text-sm font-mono whitespace-pre-wrap wrap-break-word p-3 max-h-80 overflow-y-auto"
          tabindex="0"
          :aria-label="`Changes from ${base.label}`"
        ><span
          v-for="(line, i) in diff"
          :key="i"
          class="block"
          :class="line.kind === 'added' ? 'bg-success/10' : line.kind === 'removed' ? 'bg-error/10 line-through' : 'text-toned'"
        ><span
          aria-hidden="true"
          :class="line.kind === 'added' ? 'text-success font-bold' : line.kind === 'removed' ? 'text-error font-bold' : ''"
        >{{ line.kind === 'added' ? '+ ' : line.kind === 'removed' ? '− ' : '  ' }}</span><span
          class="sr-only"
        >{{ line.kind === 'added' ? 'Added: ' : line.kind === 'removed' ? 'Removed: ' : '' }}</span>{{ line.kind === 'fold' ? '…' : line.text }}</span></pre>
      </div>
    </section>

    <section class="lg:col-span-2 rounded-2xl border border-default bg-default p-4 space-y-4">
      <UTabs
        v-model="side"
        :items="sideItems"
        :content="false"
        size="sm"
        variant="link"
        class="w-full"
        :ui="{ trigger: 'data-[state=inactive]:text-toned' }"
      />

      <div
        v-if="side === 'variables'"
        class="space-y-3"
      >
        <UAlert
          v-for="c in checks.filter(x => x.fix && !x.ok)"
          :key="c.label"
          :color="c.level === 'block' ? 'error' : 'warning'"
          variant="subtle"
          :title="c.label"
          :actions="[c.fix?.add
            ? { label: 'Add them', color: 'neutral', variant: 'outline', onClick: () => addVariables(c.fix!.add!) }
            : { label: 'Remove them', color: 'neutral', variant: 'outline', onClick: () => removeVariables(c.fix!.remove!) }]"
        />
        <PromptVariableEditor v-model="variables" />
      </div>

      <div
        v-else-if="side === 'preview'"
        class="space-y-3"
      >
        <p class="text-sm text-toned">
          What an agent receives with these values (empty: the variable's default).
        </p>
        <UFormField
          v-for="v in variables.filter(x => x.name)"
          :key="v.name"
          :label="v.name"
          :ui="{ label: 'font-mono' }"
        >
          <UInput
            v-model="sample[v.name]"
            :placeholder="v.default || ''"
            class="w-full"
          />
        </UFormField>
        <PromptLiveContent
          :content="previewed"
          max-height="20rem"
        />
      </div>

      <div
        v-else
        class="space-y-4"
        aria-live="polite"
      >
        <ul class="space-y-1.5 text-sm">
          <li
            v-for="c in [...checks.filter(x => x.level === 'block'), ...checks.filter(x => x.level === 'warn')]"
            :key="c.label"
            class="flex items-start gap-2"
          >
            <UIcon
              :name="c.ok ? 'i-lucide-circle-check' : c.level === 'block' ? 'i-lucide-circle-x' : 'i-lucide-triangle-alert'"
              class="size-4 mt-0.5 shrink-0"
              :class="c.ok ? 'text-success' : c.level === 'block' ? 'text-error' : 'text-warning'"
            />
            <span>
              <span class="sr-only">{{ c.ok ? 'Passed:' : c.level === 'block' ? 'Must fix:' : 'Warning:' }} </span>{{ c.label }}
            </span>
          </li>
        </ul>
        <div>
          <p class="text-sm font-medium mb-1.5">
            A good prompt usually…
          </p>
          <ul class="space-y-1.5 text-sm">
            <li
              v-for="c in tips"
              :key="c.label"
              class="flex items-start gap-2"
            >
              <UIcon
                :name="c.ok ? 'i-lucide-circle-check' : 'i-lucide-circle'"
                class="size-4 mt-0.5 shrink-0"
                :class="c.ok ? 'text-success' : 'text-toned'"
              />
              <span :class="c.ok ? '' : 'text-toned'"><span class="sr-only">{{ c.ok ? 'Done:' : 'Not yet:' }} </span>{{ c.label }}</span>
            </li>
          </ul>
          <p class="text-xs text-toned mt-2">
            Suggestions only — they never stop you saving.
          </p>
        </div>
      </div>
      <p
        v-if="side !== 'checks' && (blocking.length || warnings.length)"
        class="text-xs"
      >
        <UButton
          :label="blocking.length ? `${blocking.length} thing${blocking.length > 1 ? 's' : ''} to fix before saving` : `${warnings.length} warning${warnings.length > 1 ? 's' : ''}`"
          size="xs"
          variant="link"
          :color="blocking.length ? 'error' : 'warning'"
          class="px-0"
          @click="side = 'checks'"
        />
      </p>
    </section>

    <UModal
      v-model:open="askName"
      title="New variable"
      description="Letters, digits and _; it starts with a letter or _."
    >
      <template #body>
        <form
          class="primary-aa flex gap-2"
          @submit.prevent="addAndInsert"
        >
          <UInput
            v-model="newName"
            placeholder="product_name"
            aria-label="Variable name"
            class="flex-1 font-mono"
            autofocus
          />
          <UButton
            type="submit"
            label="Insert"
          />
        </form>
      </template>
    </UModal>
  </div>
</template>
