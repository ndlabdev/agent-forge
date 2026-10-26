<script setup lang="ts">
/** What a chart's tooltip says: the day (or label), then each series with its
 * value — the look of the library's own tooltip (the --vis-tooltip-* vars),
 * filled from data we pass rather than its guess at the row. */
defineProps<{
  title: string
  rows: { name: string, color: string, value: string }[]
}>()
</script>

<template>
  <div style="display: flex; flex-direction: column">
    <div style="color: var(--vis-tooltip-title-color); font-size: var(--vis-tooltip-title-font-size); font-weight: var(--vis-tooltip-title-font-weight); padding: var(--vis-tooltip-title-padding); border-bottom: var(--vis-tooltip-title-border-bottom); margin-bottom: 0.25rem">
      {{ title }}
    </div>
    <div style="display: grid; grid-template-columns: auto 1fr auto; align-items: center; gap: var(--vis-tooltip-content-gap); padding: var(--vis-tooltip-content-padding)">
      <template
        v-for="r in rows"
        :key="r.name"
      >
        <span :style="{ width: '8px', height: '8px', borderRadius: '50%', backgroundColor: r.color }" />
        <span style="color: var(--vis-tooltip-label-color); font-size: var(--vis-tooltip-label-font-size); white-space: nowrap; margin-right: 1rem">{{ r.name }}</span>
        <span style="color: var(--vis-tooltip-value-color); font-size: var(--vis-tooltip-value-font-size); font-weight: var(--vis-tooltip-value-font-weight); text-align: right; font-variant-numeric: tabular-nums">{{ r.value }}</span>
      </template>
    </div>
  </div>
</template>
