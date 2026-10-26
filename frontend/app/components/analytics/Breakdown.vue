<script setup lang="ts">
/** One way of splitting the period (by agent, reason, source, model): a
 * table whose every row opens its runs. */
defineProps<{
  title: string
  count?: number
  columns: { label: string, align?: 'right' }[]
  rows: { key: string, label: string, hint?: string, to: string, cells: { text: string, tone?: 'error' | 'muted' }[] }[]
  empty: string
  more?: { text: string, to: string }
  testid?: string
}>()
</script>

<template>
  <section
    class="rounded-xl border border-default bg-default overflow-hidden"
    :aria-label="title"
    :data-testid="testid"
  >
    <h2 class="px-4 sm:px-5 py-3 text-sm font-semibold">
      {{ title }}<span
        v-if="count !== undefined"
        class="font-normal text-toned"
      > · {{ formatNumber(count) }}</span>
    </h2>
    <p
      v-if="!rows.length"
      class="px-4 sm:px-5 pb-4 text-sm text-toned"
    >
      {{ empty }}
    </p>
    <div
      v-else
      class="overflow-x-auto"
    >
      <table class="w-full text-sm">
        <thead>
          <tr class="text-left text-xs text-toned border-t border-default">
            <th
              v-for="(c, i) in columns"
              :key="c.label"
              class="font-medium py-2"
              :class="[c.align === 'right' ? 'text-right' : '', i === 0 ? 'px-4 sm:px-5' : i === columns.length - 1 ? 'px-4 sm:px-5' : 'px-2']"
            >
              {{ c.label }}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="r in rows"
            :key="r.key"
            class="border-t border-default hover:bg-elevated/50"
          >
            <td class="px-4 sm:px-5 py-2 min-w-0">
              <NuxtLink
                :to="r.to"
                class="underline-offset-2 hover:underline wrap-break-word"
              >{{ r.label }}</NuxtLink>
              <p
                v-if="r.hint"
                class="text-xs text-toned"
              >
                {{ r.hint }}
              </p>
            </td>
            <td
              v-for="(c, i) in r.cells"
              :key="i"
              class="py-2 text-right tabular-nums whitespace-nowrap"
              :class="[i === r.cells.length - 1 ? 'px-4 sm:px-5' : 'px-2', c.tone === 'error' ? 'text-error font-semibold' : c.tone === 'muted' ? 'text-toned' : '']"
            >
              {{ c.text }}
            </td>
          </tr>
          <tr
            v-if="more"
            class="border-t border-default"
          >
            <td
              :colspan="columns.length"
              class="px-4 sm:px-5 py-2 text-xs text-toned"
            >
              <NuxtLink
                :to="more.to"
                class="underline underline-offset-2"
              >{{ more.text }}</NuxtLink>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
