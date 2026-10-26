<script setup lang="ts">
import { useDeselectOrgMutation, useMyOrgsQuery, useSwitchOrgMutation } from '~/queries/useOrg'
import { useUserQuery } from '~/queries/useUser'
import { getErrorMessage } from '~/utils/error'

/** Which space the app shows — yours, or one of your organizations. It sits
 * once in the sidebar (layouts/default): most pages show the selected space
 * (Dashboard, Agents, the Library, Analytics, Activity, secrets). The same
 * switch as Settings → Organization; only for someone in an organization. */
defineProps<{ collapsed?: boolean }>()

const toast = useToast()
const { data: me } = useUserQuery()
const { data } = useMyOrgsQuery()
const orgs = computed(() => (data.value?.data ?? []).filter(o => o.is_active))
// The selected organization, if you are still in it (the server forgets one you left).
const current = computed(() => {
  const id = me.value?.data?.active_org_id
  return orgs.value.some(o => o.id === id) ? id! : 'personal'
})
const currentName = computed(() => orgs.value.find(o => o.id === current.value)?.name ?? 'Personal')
const switchOrg = useSwitchOrgMutation()
const deselect = useDeselectOrgMutation()
const busy = computed(() => switchOrg.isPending.value || deselect.isPending.value)

async function choose(value: string) {
  if (value === current.value || busy.value) return
  try {
    if (value === 'personal') await deselect.mutateAsync()
    else await switchOrg.mutateAsync(value)
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t switch', description: getErrorMessage(err, ''), color: 'error' })
  }
}

const items = computed(() => [
  { label: 'Personal', value: 'personal', icon: 'i-lucide-user' },
  ...orgs.value.map(o => ({ label: o.name, value: o.id, icon: 'i-lucide-building-2' }))
])
const menu = computed(() => [items.value.map(i => ({
  label: i.label,
  icon: i.icon,
  type: 'checkbox' as const,
  checked: i.value === current.value,
  onSelect: () => choose(i.value)
}))])
</script>

<template>
  <template v-if="orgs.length">
    <UDropdownMenu
      v-if="collapsed"
      :items="menu"
      :content="{ side: 'right', align: 'start' }"
    >
      <UButton
        :icon="current === 'personal' ? 'i-lucide-user' : 'i-lucide-building-2'"
        color="neutral"
        variant="outline"
        square
        :loading="busy"
        :aria-label="`Showing ${currentName} — switch`"
        data-testid="space-switch"
      />
    </UDropdownMenu>
    <div
      v-else
      class="w-full space-y-1"
    >
      <p
        id="space-switch-label"
        class="px-1 text-xs text-toned"
      >
        Showing
      </p>
      <USelect
        :model-value="current"
        :items="items"
        value-key="value"
        :icon="current === 'personal' ? 'i-lucide-user' : 'i-lucide-building-2'"
        :loading="busy"
        aria-labelledby="space-switch-label"
        class="w-full"
        data-testid="space-switch"
        @update:model-value="choose($event as string)"
      />
    </div>
  </template>
</template>
