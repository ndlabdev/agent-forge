<script setup lang="ts">
import type { AlertRuleOut } from '~/types/alert'
import { kindOf, ruleChip, ruleSentence } from '~/utils/alerts'

/** One rule as a sentence, where it stands now, how it tells, on or off
 * (docs/ALERTS_PLAN.md). On an agent's own Alerts tab: no delete. */
const props = defineProps<{
  rule: AlertRuleOut
  inAgent?: boolean
}>()

defineEmits<{
  toggle: []
  delete: []
}>()

const chip = computed(() => ruleChip(props.rule))
const how = computed(() => [props.rule.channel_in_app && 'App', props.rule.channel_email && 'Email'].filter(Boolean).join(' · ') || 'Nowhere')
const icon = computed(() => kindOf(props.rule).icon)
</script>

<template>
  <div
    class="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3.5 bg-default"
    data-testid="alert-rule"
  >
    <UIcon
      :name="icon"
      class="size-4 text-toned shrink-0"
    />
    <div class="flex-[1_1_18rem] min-w-0">
      <NuxtLink
        :to="`/alerts/${rule.id}`"
        class="font-semibold hover:text-primary wrap-anywhere"
      >
        {{ ruleSentence(rule) }}
      </NuxtLink>
      <p
        v-if="rule.name !== ruleSentence(rule)"
        class="text-sm text-toned wrap-anywhere"
      >
        {{ rule.name }}
      </p>
    </div>
    <UBadge
      :color="chip.color"
      variant="outline"
      class="shrink-0"
    >
      {{ chip.label }}
    </UBadge>
    <span class="text-sm text-toned w-24 shrink-0">{{ how }}</span>
    <div class="flex items-center gap-1 shrink-0">
      <USwitch
        :model-value="rule.is_active"
        :aria-label="`${ruleSentence(rule)}: on`"
        @update:model-value="$emit('toggle')"
      />
      <UButton
        :to="`/alerts/${rule.id}`"
        icon="i-lucide-pencil"
        color="neutral"
        variant="ghost"
        size="xs"
        :aria-label="`Edit: ${ruleSentence(rule)}`"
      />
      <UButton
        v-if="!inAgent"
        :aria-label="`Delete: ${ruleSentence(rule)}`"
        icon="i-lucide-trash-2"
        color="error"
        variant="ghost"
        size="xs"
        @click="$emit('delete')"
      />
    </div>
  </div>
</template>
