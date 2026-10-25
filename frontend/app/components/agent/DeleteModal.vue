<script setup lang="ts">
import { useAgentOverviewQuery, useDeleteAgentMutation, useRestoreAgentMutation } from '~/queries/useAgents'

/** Deleting an agent (docs/AGENTS_UI_PLAN.md §7): says what stops — its
 * schedules pause, its trigger URL, widget and MCP / A2A stop answering,
 * those it's shared with lose it — that it can be restored for 30 days, and
 * offers to delete it for good now. After: a toast with Undo. */
const props = defineProps<{ agent: { id: string, name: string, org_id?: string | null } | null }>()
const emit = defineEmits<{ close: [], deleted: [id: string] }>()

const toast = useToast()
const open = computed({
  get: () => !!props.agent,
  set: (v: boolean) => {
    if (!v) emit('close')
  }
})
const id = computed(() => props.agent?.id ?? '')
const overviewQ = useAgentOverviewQuery(id, open)
const o = computed(() => overviewQ.data.value?.data ?? null)
const now = ref(false)
watch(open, (v) => {
  if (v) now.value = false
})

const stops = computed(() => {
  const x = o.value
  if (!x) return []
  const out: string[] = []
  if (x.schedules.active) out.push(`${x.schedules.active} schedule${x.schedules.active === 1 ? '' : 's'} pause${x.schedules.active === 1 ? 's' : ''}`)
  if (x.webhooks) out.push('its trigger URL stops answering')
  if (x.widget_on) out.push('its website widget stops answering')
  if (x.members) out.push(`${x.members} ${x.members === 1 ? 'person' : 'people'} it's shared with can't use it`)
  if (x.published) out.push('its Gallery listing stays (it\'s a copy), but you can\'t publish new versions')
  return out
})
const blockedBy = computed(() => o.value?.step_of ?? [])

const remove = useDeleteAgentMutation()
const restore = useRestoreAgentMutation()
async function confirm() {
  const agent = props.agent
  if (!agent) return
  try {
    await remove.mutateAsync({ id: agent.id, now: now.value })
    emit('deleted', agent.id)
    emit('close')
    toast.add({
      title: `${agent.name} deleted`,
      description: now.value ? 'Deleted for good.' : 'You can restore it for 30 days, from Agents → Recently deleted.',
      color: 'success',
      duration: 10000,
      actions: now.value
        ? undefined
        : [{
            label: 'Undo', color: 'neutral', variant: 'outline',
            onClick: async () => {
              try {
                await restore.mutateAsync(agent.id)
                toast.add({ title: `${agent.name} restored`, color: 'success' })
              } catch (err: unknown) {
                toast.add({ title: 'Couldn\'t restore it', description: getErrorMessage(err, ''), color: 'error' })
              }
            }
          }]
    })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t delete it', description: getErrorMessage(err, ''), color: 'error' })
  }
}
</script>

<template>
  <UModal
    v-model:open="open"
    :title="`Delete ${agent?.name ?? 'this agent'}?`"
    description="What deleting it stops, and how to get it back."
  >
    <template #body>
      <div
        class="space-y-4 text-sm"
        data-testid="agent-delete"
      >
        <USkeleton
          v-if="overviewQ.isLoading.value"
          class="h-16 rounded-lg"
        />
        <template v-else>
          <UAlert
            v-if="blockedBy.length"
            color="error"
            variant="outline"
            icon="i-lucide-circle-x"
            title="It's a step of another agent"
            :description="`${blockedBy.map(a => a.name).join(', ')} run${blockedBy.length === 1 ? 's' : ''} it as a step. Take it out of their steps first.`"
          />
          <ul
            v-if="stops.length"
            class="list-disc pl-5 space-y-1"
          >
            <li
              v-for="s in stops"
              :key="s"
            >
              {{ s }}
            </li>
          </ul>
          <p v-else-if="overviewQ.isError.value">
            Its schedules pause; its trigger URL, widget and MCP / A2A stop answering.
          </p>
          <p v-else-if="!blockedBy.length">
            Nothing else uses it.
          </p>
          <p
            v-if="!now"
            class="text-toned"
          >
            You can restore it — with its memory, knowledge and settings — for 30 days, from Agents → Recently deleted.
          </p>
          <UCheckbox
            v-model="now"
            label="Delete it for good now"
            description="Its memory (what it remembers about people) is removed at once, and it can't be restored."
          />
        </template>
      </div>
    </template>
    <template #footer>
      <div class="flex justify-end gap-2 w-full">
        <UButton
          color="neutral"
          variant="outline"
          label="Cancel"
          @click="emit('close')"
        />
        <UButton
          color="error"
          :label="now ? 'Delete for good' : 'Delete'"
          :loading="remove.isPending.value"
          :disabled="blockedBy.length > 0 || overviewQ.isLoading.value"
          @click="confirm"
        />
      </div>
    </template>
  </UModal>
</template>
