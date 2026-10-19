<script setup lang="ts">
const people = [
  { name: 'Maya', role: 'Owner', access: 'Manages every agent', spend: 92 },
  { name: 'Leo', role: 'Admin', access: 'Manages every agent', spend: 64 },
  { name: 'Ana', role: 'Member', access: 'Support triage · Manage', spend: 41 },
  { name: 'Sam', role: 'Viewer', access: 'Support triage · Use', spend: 12 }
]
</script>

<template>
  <LandingVisualFrame label="A team: four people with roles, how far an agent is shared with each, and their spending this month.">
    <div class="flex items-center justify-between">
      <p class="font-semibold">
        Acme Inc · team
      </p>
      <span class="text-xs text-muted">credits this month</span>
    </div>
    <ul class="divide-y divide-default">
      <li
        v-for="p in people"
        :key="p.name"
        class="flex items-center gap-3 py-2.5"
      >
        <span class="flex size-8 shrink-0 items-center justify-center rounded-full bg-primary/10 text-xs font-semibold text-primary">{{ p.name[0] }}</span>
        <div class="min-w-0 flex-1">
          <p class="flex items-center gap-2">
            {{ p.name }}
            <UBadge
              size="sm"
              color="neutral"
              variant="subtle"
            >
              {{ p.role }}
            </UBadge>
          </p>
          <p class="truncate text-xs text-muted">
            {{ p.access }}
          </p>
        </div>
        <div class="w-20">
          <div class="h-1.5 rounded-full bg-muted">
            <div
              class="h-1.5 rounded-full bg-primary"
              :style="{ width: `${p.spend}%` }"
            />
          </div>
        </div>
      </li>
    </ul>
  </LandingVisualFrame>
</template>
