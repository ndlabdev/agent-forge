<script setup lang="ts">
import type { AuditItem } from '~/types/settings'
import { formatDateTimeShort } from '~/utils/formatters'

/** One line of the security log: what, ×how many, from where, when. */
const props = defineProps<{
  item: AuditItem
  /** Whose event (Admin › User events). */
  who?: string
}>()

const TONE: Record<AuditItem['tone'], string> = {
  error: 'text-error bg-error/10',
  warning: 'text-warning bg-warning/10',
  success: 'text-success bg-success/10',
  info: 'text-info bg-info/10',
  neutral: 'text-toned bg-elevated'
}
const when = computed(() => {
  const last = new Date(props.item.created_at)
  const time = (d: Date) => d.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' })
  if (props.item.count > 1) return `${time(new Date(props.item.first_at))}–${time(last)}`
  return formatDateTimeShort(props.item.created_at)
})
// Details worth reading: a name or a reason, not internal ids.
const details = computed(() => {
  const d = props.item.details
  if (!d) return null
  if (!/^\w+=/.test(d)) return d
  // "provider=openai agent=1f2e…" → "openai"
  const values = [...d.matchAll(/\w+=('[^']*'|\S+)/g)].map(m => m[1]!.replace(/^'|'$/g, ''))
    .filter(v => !/^[0-9a-f-]{8,}$/i.test(v))
  return values.join(' · ') || null
})
</script>

<template>
  <li class="flex items-start gap-3 px-4 py-3">
    <span
      class="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-lg"
      :class="TONE[item.tone]"
    >
      <UIcon
        :name="item.icon"
        class="size-4"
      />
    </span>
    <div class="min-w-0 flex-1">
      <p class="text-sm font-medium text-highlighted">
        {{ item.label }}
        <span
          v-if="item.count > 1"
          class="ms-1 font-normal text-toned tabular-nums"
          :aria-label="`${item.count} times`"
        >×{{ item.count }}</span>
        <span
          v-if="who"
          class="ms-2 font-normal text-toned"
        >{{ who }}</span>
      </p>
      <p
        v-if="details"
        class="text-sm text-default truncate"
      >
        {{ details }}
      </p>
      <p class="text-xs text-toned truncate">
        <span v-if="item.device">{{ details ? 'from ' : '' }}{{ item.device }} · </span>
        <span v-if="item.ip_address">{{ item.ip_address }} · </span>
        <span>{{ when }}</span>
      </p>
    </div>
  </li>
</template>
