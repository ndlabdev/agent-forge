<script setup lang="ts">
import { COMPARE } from '~/utils/landing'

// Compared by kind, no product names (docs/LANDING_V2_PLAN.md Q3) — and honest
// about the one row where building it yourself wins. A table on desktop that
// scrolls inside itself on a phone.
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
    <div
      class="mt-12 overflow-x-auto rounded-2xl border border-default bg-default p-2"
      tabindex="0"
      role="region"
      aria-label="Comparison table"
    >
      <table class="w-full min-w-[44rem] border-separate border-spacing-0 text-sm">
        <caption class="sr-only">
          A chat assistant, building it yourself and Heedpilot, compared
        </caption>
        <thead>
          <tr>
            <td class="w-[22%]" />
            <th
              scope="col"
              class="px-4 py-3 text-left text-xs font-semibold tracking-wide text-muted uppercase"
            >
              A chat assistant
            </th>
            <th
              scope="col"
              class="px-4 py-3 text-left text-xs font-semibold tracking-wide text-muted uppercase"
            >
              Build it yourself
            </th>
            <th
              scope="col"
              class="rounded-t-xl bg-primary/10 px-4 py-3 text-left text-xs font-semibold tracking-wide text-primary uppercase"
            >
              Heedpilot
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
              class="border-t border-default px-4 py-3.5 text-left align-top font-semibold"
            >
              {{ row.row }}
            </th>
            <td class="border-t border-default px-4 py-3.5 align-top text-muted">
              <template v-if="row.chat === '—'">
                <span aria-hidden="true">—</span><span class="sr-only">No</span>
              </template>
              <template v-else>
                {{ row.chat }}
              </template>
            </td>
            <td class="border-t border-default px-4 py-3.5 align-top text-muted">
              {{ row.diy }}
            </td>
            <td
              class="border-t border-primary/15 bg-primary/10 px-4 py-3.5 align-top font-medium"
              :class="i === COMPARE.length - 1 && 'rounded-b-xl'"
            >
              {{ row.us }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
