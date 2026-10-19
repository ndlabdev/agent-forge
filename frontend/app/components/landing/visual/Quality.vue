<script setup lang="ts">
const cases = [
  { name: 'Refund within 30 days', v1: true, v2: true },
  { name: 'Order not found', v1: false, v2: true },
  { name: 'Asks for a human', v1: true, v2: true },
  { name: 'Angry customer, no order id', v1: false, v2: true }
]
</script>

<template>
  <LandingVisualFrame label="An eval suite: version 4 passes more test cases than version 3, and Auto-Optimize proposes a prompt that is tested before it is applied.">
    <div class="flex items-center justify-between">
      <p class="font-semibold">
        Support triage · eval suite
      </p>
      <span class="text-xs text-muted">4 cases</span>
    </div>
    <table class="w-full text-left text-sm">
      <thead class="text-xs text-muted">
        <tr>
          <th class="pb-2 font-medium">
            Case
          </th>
          <th class="pb-2 text-center font-medium">
            v3
          </th>
          <th class="pb-2 text-center font-medium">
            v4
          </th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="c in cases"
          :key="c.name"
          class="border-t border-default"
        >
          <td class="py-2 pr-2">
            {{ c.name }}
          </td>
          <td class="py-2 text-center">
            <UIcon
              :name="c.v1 ? 'i-lucide-check' : 'i-lucide-x'"
              :class="c.v1 ? 'text-emerald-500' : 'text-red-500'"
            />
          </td>
          <td class="py-2 text-center">
            <UIcon
              :name="c.v2 ? 'i-lucide-check' : 'i-lucide-x'"
              :class="c.v2 ? 'text-emerald-500' : 'text-red-500'"
            />
          </td>
        </tr>
      </tbody>
    </table>
    <div class="flex items-center gap-2 rounded-lg border border-primary/30 bg-primary/5 px-3 py-2 text-xs">
      <UIcon
        name="i-lucide-wand-sparkles"
        class="size-4 shrink-0 text-primary"
      />
      Auto-Optimize: a new prompt passes 4 of 4 — tested, ready to apply.
    </div>
  </LandingVisualFrame>
</template>
