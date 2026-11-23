<script setup lang="ts">
import { COMPARE, type CompareCell, type CompareMark } from '~/utils/landing'

// Why Heedpilot (v3, direction C1): compared by kind, no product names (Q3),
// each cell led by a mark so the eye can run down a column — included, you'd
// build it, or not there. A table from md up; one card per row on a phone.
// Honest about the last row, where building it yourself wins.
const MARKS: Record<CompareMark, { icon: string, label: string, class: string }> = {
  yes: { icon: 'i-lucide-check', label: 'Included', class: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-400' },
  build: { icon: 'i-lucide-wrench', label: 'You build it', class: 'bg-amber-100 text-amber-700 dark:bg-amber-500/15 dark:text-amber-400' },
  no: { icon: 'i-lucide-minus', label: 'Not there', class: 'bg-elevated text-dimmed' }
}
const COLUMNS = [
  { key: 'chat', label: 'A chat assistant' },
  { key: 'diy', label: 'Build it yourself' },
  { key: 'us', label: 'Heedpilot' }
] as const

/** A cell's words for a screen reader: the mark, then the text. */
function said(c: CompareCell): string {
  return c.text ? `${MARKS[c.mark].label}: ${c.text}` : MARKS[c.mark].label
}
</script>

<template>
  <section
    id="compare"
    aria-labelledby="compare-title"
    class="scroll-mt-20 mx-auto max-w-6xl px-4 py-20 sm:px-6 sm:py-28"
  >
    <LandingSectionHeading
      id="compare-title"
      eyebrow="Why Heedpilot"
      title="Not another chat assistant — and no platform to build"
      center
    />

    <ul
      class="mt-10 flex flex-wrap justify-center gap-x-6 gap-y-2 text-sm text-toned"
      aria-label="What the marks mean"
    >
      <li
        v-for="(m, key) in MARKS"
        :key="key"
        class="flex items-center gap-2"
      >
        <span
          class="flex size-5 items-center justify-center rounded-full"
          :class="m.class"
          aria-hidden="true"
        ><UIcon
          :name="m.icon"
          class="size-3"
        /></span>{{ m.label }}
      </li>
    </ul>

    <!-- md and up: a table -->
    <div class="mt-6 hidden rounded-2xl border border-default bg-default p-2 md:block">
      <table class="w-full border-separate border-spacing-0 text-sm">
        <caption class="sr-only">
          A chat assistant, building it yourself and Heedpilot, compared
        </caption>
        <thead>
          <tr>
            <td class="w-[22%]" />
            <th
              v-for="col in COLUMNS"
              :key="col.key"
              scope="col"
              class="px-4 py-3 text-left text-xs font-semibold tracking-wide uppercase"
              :class="col.key === 'us' ? 'rounded-t-xl bg-primary/10 text-primary' : 'text-muted'"
            >
              {{ col.label }}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="(row, i) in COMPARE"
            :key="row.row"
          >
            <th
              scope="row"
              class="border-t border-default px-4 py-3 text-left align-top font-semibold"
            >
              {{ row.row }}
            </th>
            <td
              v-for="col in COLUMNS"
              :key="col.key"
              class="px-4 py-3 align-top"
              :class="col.key === 'us'
                ? ['border-t border-primary/15 bg-primary/10 font-medium', i === COMPARE.length - 1 && 'rounded-b-xl']
                : 'border-t border-default text-toned'"
            >
              <span class="flex gap-2.5">
                <span
                  class="mt-px flex size-[1.125rem] shrink-0 items-center justify-center rounded-full"
                  :class="MARKS[row[col.key].mark].class"
                  aria-hidden="true"
                ><UIcon
                  :name="MARKS[row[col.key].mark].icon"
                  class="size-3"
                /></span>
                <span class="sr-only">{{ said(row[col.key]) }}</span>
                <span aria-hidden="true">{{ row[col.key].text }}</span>
              </span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- A phone: one card per row -->
    <ul
      class="mt-6 space-y-3 md:hidden"
      role="list"
    >
      <li
        v-for="row in COMPARE"
        :key="row.row"
        class="rounded-2xl border border-default bg-default p-4"
      >
        <h3 class="font-semibold">
          {{ row.row }}
        </h3>
        <dl class="mt-2.5 space-y-1.5 text-sm">
          <div
            v-for="col in COLUMNS"
            :key="col.key"
            class="flex gap-2.5"
            :class="col.key === 'us' ? 'rounded-lg bg-primary/10 px-2.5 py-1.5 font-medium' : 'text-toned'"
          >
            <dt class="flex shrink-0 gap-2.5">
              <span
                class="mt-px flex size-[1.125rem] shrink-0 items-center justify-center rounded-full"
                :class="MARKS[row[col.key].mark].class"
                aria-hidden="true"
              ><UIcon
                :name="MARKS[row[col.key].mark].icon"
                class="size-3"
              /></span>
              <span :class="col.key === 'us' && 'text-primary'">{{ col.label }}</span>
            </dt>
            <dd>
              <span class="sr-only">{{ MARKS[row[col.key].mark].label }}</span>
              <template v-if="row[col.key].text">
                <span aria-hidden="true">· </span>{{ row[col.key].text }}
              </template>
            </dd>
          </div>
        </dl>
      </li>
    </ul>
  </section>
</template>
