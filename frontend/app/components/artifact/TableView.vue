<script setup lang="ts">
import type { TableSpec } from '~/types/artifact'

defineProps<{ spec: TableSpec, maxHeight?: string }>()

const numeric = (t: string) => t === 'number' || t === 'percent' || t === 'currency'
</script>

<template>
  <div
    class="overflow-auto rounded-md border border-default"
    :style="{ maxHeight: maxHeight || '24rem' }"
  >
    <table class="w-full text-xs">
      <thead class="sticky top-0 bg-elevated">
        <tr>
          <th
            v-for="(c, i) in spec.columns"
            :key="i"
            class="px-2.5 py-1.5 font-medium text-muted whitespace-nowrap"
            :class="numeric(c.type) ? 'text-right' : 'text-left'"
          >
            {{ c.label }}<span
              v-if="c.unit && !c.label.includes(c.unit)"
              class="font-normal"
            > ({{ c.unit }})</span>
          </th>
        </tr>
      </thead>
      <tbody class="divide-y divide-default">
        <tr
          v-for="(r, ri) in spec.rows"
          :key="ri"
          class="hover:bg-muted/30"
        >
          <td
            v-for="(cell, ci) in r"
            :key="ci"
            class="px-2.5 py-1.5"
            :class="numeric(spec.columns[ci]?.type || 'text') ? 'text-right tabular-nums whitespace-nowrap' : 'text-left'"
          >
            {{ cell }}
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
