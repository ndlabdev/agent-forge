<script setup lang="ts">
import type { Widget } from '~/types/widget'

const props = defineProps<{
  widget: Widget
  loading: boolean
}>()

const emit = defineEmits<{
  save: [visitorTools: string[], dailyLimit: number]
}>()

const { toolLabels } = useToolMaps()

const form = reactive({
  visitorTools: [...props.widget.visitor_tools],
  dailyLimit: props.widget.daily_limit
})

// Only the saved settings reset the form (not every refetch of today's count).
watch(() => [props.widget.visitor_tools, props.widget.daily_limit] as const, ([tools, limit]) => {
  form.visitorTools = [...tools]
  form.dailyLimit = limit
})

function toggle(tool: string, on: boolean | 'indeterminate') {
  form.visitorTools = on === true
    ? [...form.visitorTools, tool]
    : form.visitorTools.filter(t => t !== tool)
}

const limitValid = computed(() => Number.isInteger(form.dailyLimit) && form.dailyLimit >= 1 && form.dailyLimit <= 100000)

function handleSave() {
  if (!limitValid.value) return
  emit('save', form.visitorTools.filter(t => props.widget.action_tools.includes(t)), form.dailyLimit)
}
</script>

<template>
  <div class="rounded-xl border border-default bg-default p-5 sm:p-6 space-y-5">
    <div class="flex items-center gap-3">
      <div class="flex items-center justify-center size-10 rounded-xl bg-amber-100 dark:bg-amber-900/30">
        <UIcon
          name="i-lucide-shield"
          class="size-5 text-amber-600 dark:text-amber-400"
        />
      </div>
      <div>
        <p class="text-sm font-semibold">
          What visitors can do
        </p>
        <p class="text-xs text-muted mt-0.5">
          Anyone on your website can write to this agent. Each message is a run of yours, paid from your credits.
        </p>
      </div>
    </div>

    <UFormField
      label="Tools that act"
      description="Visitors' messages may use the agent's read-only tools (web search, knowledge, calculator…). Tools that send, change or run something are off for visitors unless you turn them on here. A tool that waits for your approval stays off."
    >
      <p
        v-if="widget.action_tools.length === 0"
        class="text-xs text-muted mt-1"
      >
        This agent has no such tools.
      </p>
      <div
        v-else
        class="flex flex-wrap gap-x-5 gap-y-2 mt-1"
      >
        <UCheckbox
          v-for="tool in widget.action_tools"
          :id="`widget-visitor-tool-${tool}`"
          :key="tool"
          :model-value="form.visitorTools.includes(tool)"
          :label="toolLabels[tool] || tool"
          @update:model-value="toggle(tool, $event)"
        />
      </div>
    </UFormField>

    <UFormField
      label="Messages a day"
      description="For all visitors together (UTC days). You're told at 80% and when it's reached; after that, visitors are asked to come back tomorrow."
      :error="limitValid ? undefined : 'From 1 to 100,000'"
    >
      <UInput
        v-model.number="form.dailyLimit"
        type="number"
        :min="1"
        :max="100000"
        icon="i-lucide-gauge"
        class="w-48"
      />
    </UFormField>

    <div class="flex justify-end">
      <UButton
        label="Save"
        icon="i-lucide-check"
        size="sm"
        :loading="loading"
        :disabled="!limitValid"
        @click="handleSave"
      />
    </div>
  </div>
</template>
