<script setup lang="ts">
import type { AppEntry } from '~/types/mcp-server'
import { mcpStatusOf } from '~/utils/mcp'

// One app on the Apps page: what agents can do in it, and either how it's
// connected here or a way to connect it (docs/CONNECTIONS_PLAN.md U1).
const props = defineProps<{
  app: AppEntry
  /** You may connect apps here (a paid plan; for an organization, its owner or an admin). */
  canConnect: boolean
  connecting?: boolean
}>()
const emit = defineEmits<{ connect: [] }>()

const connection = computed(() => props.app.connections[0] ?? null)
const status = computed(() => connection.value ? mcpStatusOf(connection.value) : null)
</script>

<template>
  <article
    class="relative flex flex-col gap-3 rounded-xl border border-default bg-default p-4 transition-colors hover:border-primary/40"
    data-testid="app-tile"
  >
    <div class="flex items-center gap-3">
      <span class="flex size-10 shrink-0 items-center justify-center rounded-lg bg-elevated">
        <UIcon
          :name="app.icon"
          class="size-5"
          aria-hidden="true"
        />
      </span>
      <h3 class="min-w-0 font-semibold">
        <NuxtLink
          :to="`/apps/${app.key}`"
          class="after:absolute after:inset-0 after:rounded-xl focus-visible:outline-none focus-visible:after:outline-2 focus-visible:after:outline-primary"
        >{{ app.name }}</NuxtLink>
      </h3>
    </div>
    <p class="text-sm text-toned text-pretty">
      {{ app.description }}
    </p>
    <p
      v-if="app.note"
      class="text-xs text-muted"
    >
      {{ app.note }}
    </p>
    <div class="mt-auto flex flex-wrap items-center gap-x-3 gap-y-2 pt-1 text-xs text-muted">
      <template v-if="connection && status">
        <McpServerStatusPill :status="status" />
        <span>
          {{ connection.scope === 'org' ? 'Organization' : 'Yours' }}
          <template v-if="connection.used_by"> · {{ connection.used_by }} agent{{ connection.used_by === 1 ? '' : 's' }}</template>
          <template v-if="app.connections.length > 1"> · +{{ app.connections.length - 1 }} more</template>
        </span>
      </template>
      <span
        v-else-if="!app.available"
        class="rounded-md bg-elevated px-2 py-0.5 font-medium text-toned"
      >Not set up yet</span>
      <UButton
        v-else-if="canConnect"
        size="xs"
        label="Connect"
        :loading="connecting"
        class="relative z-10"
        @click.prevent="emit('connect')"
      />
    </div>
  </article>
</template>
