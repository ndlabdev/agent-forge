<script setup lang="ts">
import type { DeletedAgent } from '~/types/agent'
import { useDeletedAgentsQuery, usePurgeAgentMutation, useRestoreAgentMutation } from '~/queries/useAgents'

/** Recently deleted agents (docs/AGENTS_UI_PLAN.md §7): restore one as it was,
 * or delete it for good now. Kept 30 days. */
const { org } = useOrgRole()
const toast = useToast()
const { data, isLoading, isError, refetch } = useDeletedAgentsQuery()
const items = computed(() => data.value?.data ?? [])
const restore = useRestoreAgentMutation()
const purge = usePurgeAgentMutation()
const working = ref<string | null>(null)
const purging = ref<DeletedAgent | null>(null)

async function onRestore(a: DeletedAgent) {
  working.value = a.id
  try {
    const res = await restore.mutateAsync(a.id)
    const r = res.data.restored
    const parts = [r.schedules_resumed ? `${r.schedules_resumed} schedule${r.schedules_resumed === 1 ? '' : 's'} back on` : '',
      r.prompt_missing ? 'its Prompt Library prompt was deleted meanwhile' : ''].filter(Boolean)
    toast.add({ title: `${a.name} restored`, description: parts.join(' · ') || undefined, color: r.prompt_missing ? 'warning' : 'success' })
    await refetch()
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t restore it', description: getErrorMessage(err, ''), color: 'error' })
  } finally {
    working.value = null
  }
}
async function onPurge() {
  const a = purging.value
  if (!a) return
  try {
    await purge.mutateAsync(a.id)
    toast.add({ title: `${a.name} deleted for good`, color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t delete it', description: getErrorMessage(err, ''), color: 'error' })
  } finally {
    purging.value = null
  }
}
const daysLeft = (until: string) => Math.max(Math.ceil((new Date(until).getTime() - Date.now()) / 86_400_000), 0)
</script>

<template>
  <section
    class="space-y-3"
    data-testid="agent-trash"
  >
    <p class="text-sm text-toned">
      Deleted agents are kept for 30 days: restore one and it comes back as it was — its memory, knowledge, sharing and settings; the schedules its deletion paused turn back on.
    </p>
    <USkeleton
      v-if="isLoading"
      class="h-24 rounded-xl"
    />
    <UAlert
      v-else-if="isError"
      color="error"
      variant="subtle"
      title="Couldn't load the deleted agents"
      :actions="[{ label: 'Try again', color: 'neutral', variant: 'outline', onClick: () => { refetch() } }]"
    />
    <p
      v-else-if="!items.length"
      class="text-sm text-toned py-6 text-center"
    >
      Nothing deleted in the last 30 days.
    </p>
    <ul
      v-else
      class="divide-y divide-default rounded-xl border border-default"
    >
      <li
        v-for="a in items"
        :key="a.id"
        class="p-3 sm:p-4 flex flex-wrap items-center gap-x-4 gap-y-2"
      >
        <div class="min-w-0 flex-1">
          <p class="text-sm font-medium truncate">
            {{ a.name }}
          </p>
          <p class="text-xs text-toned">
            {{ a.org_id ? (org?.name ?? 'Organization') : 'Yours' }} · deleted {{ formatTimeAgo(a.deleted_at) }}<template v-if="a.deleted_by">
              by {{ a.deleted_by }}
            </template> · {{ daysLeft(a.restorable_until) }} day{{ daysLeft(a.restorable_until) === 1 ? '' : 's' }} left<template v-if="a.schedules_paused">
              · {{ a.schedules_paused }} schedule{{ a.schedules_paused === 1 ? '' : 's' }} paused
            </template>
          </p>
        </div>
        <div class="flex gap-2">
          <UButton
            size="sm"
            color="neutral"
            variant="outline"
            icon="i-lucide-undo-2"
            label="Restore"
            :aria-label="`Restore ${a.name}`"
            :loading="working === a.id"
            @click="onRestore(a)"
          />
          <UButton
            size="sm"
            color="error"
            variant="ghost"
            label="Delete now"
            :aria-label="`Delete ${a.name} for good`"
            @click="purging = a"
          />
        </div>
      </li>
    </ul>
    <CommonConfirmModal
      :open="!!purging"
      :title="`Delete ${purging?.name ?? 'it'} for good?`"
      description="Its memory — what it remembers about people — is removed now, and it can't be restored. Its past runs stay in Runs."
      confirm-label="Delete for good"
      :loading="purge.isPending.value"
      @close="purging = null"
      @confirm="onPurge"
    />
  </section>
</template>
