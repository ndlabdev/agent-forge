<script setup lang="ts">
import type { NotificationFilters, NotificationGroup } from '~/types/notification'
import { useDeleteReadMutation, useMarkAllReadMutation, useNotificationsQuery } from '~/queries/useNotifications'
import { getErrorMessage } from '~/utils/error'

definePageMeta({ middleware: 'auth' })

// docs/NOTIFICATIONS_PLAN.md, direction A: an inbox by group (Needs you, Runs,
// Updates, Account) with counts; a section a day; repeats put together; each
// line leads where it's about; search, an agent, unread only. ?group= in the URL.
const route = useRoute()
const router = useRouter()
const toast = useToast()

const GROUPS: { id: NotificationGroup | undefined, label: string, hint: string, icon: string }[] = [
  { id: undefined, label: 'All', hint: 'everything', icon: 'i-lucide-inbox' },
  { id: 'needs', label: 'Needs you', hint: 'approvals, alerts, things that stopped', icon: 'i-lucide-hand' },
  { id: 'runs', label: 'Runs', hint: 'done, failed, schedules, evals', icon: 'i-lucide-play-circle' },
  { id: 'updates', label: 'Updates', hint: 'prompts, the Gallery, tools', icon: 'i-lucide-refresh-cw' },
  { id: 'account', label: 'Account', hint: 'access, your organization', icon: 'i-lucide-user' }
]
const group = computed<NotificationGroup | undefined>(() => {
  const g = route.query.group
  return GROUPS.some(x => x.id === g) ? g as NotificationGroup : undefined
})
function pick(id: NotificationGroup | undefined) {
  router.replace({ query: { ...route.query, group: id } })
}

const search = ref('')
const searchDebounced = refDebounced(search, 300)
const agentId = ref('')
const unreadOnly = ref(false)
const filters = computed<NotificationFilters>(() => ({
  group: group.value, q: searchDebounced.value || undefined, agent_id: agentId.value || undefined, unread_only: unreadOnly.value || undefined
}))
function clearFilters() {
  search.value = ''
  agentId.value = ''
  unreadOnly.value = false
  pick(undefined)
}

// The counts by group come with the list (everything, unfiltered).
const countsQ = useNotificationsQuery({}, 1)
const counts = computed(() => countsQ.data.value?.pages[0]?.meta.groups)
function countOf(id: NotificationGroup | undefined) {
  if (!counts.value) return null
  return id ? counts.value[id] : Object.values(counts.value).reduce((a, g) => ({ total: a.total + g.total, unread: a.unread + g.unread }), { total: 0, unread: 0 })
}
const here = computed(() => countOf(group.value))

const markAll = useMarkAllReadMutation()
const delRead = useDeleteReadMutation()
async function onMarkAll() {
  try {
    await markAll.mutateAsync(group.value)
    toast.add({ title: group.value ? `${GROUPS.find(g => g.id === group.value)!.label}: all read` : 'All read', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t mark them read', description: getErrorMessage(err, ''), color: 'error' })
  }
}
async function onClearRead() {
  try {
    const r = await delRead.mutateAsync()
    toast.add({ title: `${r.data.deleted} read notification${r.data.deleted === 1 ? '' : 's'} deleted`, color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t delete them', description: getErrorMessage(err, ''), color: 'error' })
  }
}
</script>

<template>
  <UDashboardPanel id="notifications">
    <template #header>
      <UDashboardNavbar title="Notifications">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <div class="flex items-center gap-1.5">
            <UButton
              v-if="(here?.unread ?? 0) > 0"
              icon="i-lucide-check-check"
              color="neutral"
              variant="outline"
              size="sm"
              :loading="markAll.isPending.value"
              :label="group ? 'Mark these read' : 'Mark all read'"
              @click="onMarkAll"
            />
            <UDropdownMenu
              :items="[[
                { label: 'Delete the read ones', icon: 'i-lucide-trash-2', onSelect: onClearRead },
                { label: 'Settings', icon: 'i-lucide-settings', to: '/settings/notifications' }
              ]]"
            >
              <UButton
                icon="i-lucide-ellipsis"
                color="neutral"
                variant="ghost"
                size="sm"
                aria-label="More"
              />
            </UDropdownMenu>
          </div>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="primary-aa w-full max-w-6xl flex flex-wrap gap-6 items-start">
        <!-- Groups -->
        <nav
          aria-label="Groups"
          class="flex-[1_1_14rem] max-w-full lg:max-w-60 flex flex-row flex-wrap lg:flex-col gap-1"
          data-testid="notification-groups"
        >
          <button
            v-for="g in GROUPS"
            :key="g.label"
            type="button"
            class="flex items-center gap-2.5 rounded-lg px-3 py-2 text-start text-sm"
            :class="group === g.id ? 'bg-elevated font-semibold text-highlighted' : 'hover:bg-elevated/60'"
            :aria-current="group === g.id ? 'page' : undefined"
            @click="pick(g.id)"
          >
            <UIcon
              :name="g.icon"
              class="size-4 text-toned shrink-0"
            />
            <span class="flex-1 min-w-0">
              <span class="block">{{ g.label }}</span>
              <span class="hidden lg:block text-xs text-toned font-normal">{{ g.hint }}</span>
            </span>
            <span
              v-if="countOf(g.id)?.unread"
              class="rounded-full px-2 text-xs font-semibold tabular-nums"
              :class="g.id === 'needs' ? 'bg-error text-inverted' : 'bg-elevated text-default'"
              :aria-label="`${countOf(g.id)!.unread} unread`"
            >{{ countOf(g.id)!.unread }}</span>
          </button>
        </nav>

        <!-- The list -->
        <main class="flex-[999_1_36rem] min-w-0 space-y-4">
          <div class="flex flex-wrap items-center gap-2">
            <UInput
              v-model="search"
              icon="i-lucide-search"
              placeholder="Search notifications"
              aria-label="Search notifications"
              class="flex-1 min-w-48"
            />
            <AgentSelectMenu
              v-model="agentId"
              placeholder="Any agent"
              aria-label="Agent"
              class="w-52"
            />
            <UButton
              v-if="agentId"
              size="sm"
              variant="link"
              color="neutral"
              label="Any agent"
              @click="agentId = ''"
            />
            <USwitch
              v-model="unreadOnly"
              label="Unread only"
            />
          </div>
          <NotificationList
            :filters="filters"
            @clear="clearFilters"
          />
        </main>
      </div>
    </template>
  </UDashboardPanel>
</template>
