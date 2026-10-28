<script setup lang="ts">
import { useDeselectOrgMutation, useMyOrgsQuery, useSwitchOrgMutation } from '~/queries/useOrg'
import { useUserQuery } from '~/queries/useUser'
import { getErrorMessage } from '~/utils/error'

/** Which space the app shows — yours, or one of your organizations. It sits
 * in every page's top bar (AppNavbar): most pages show the selected space
 * (Dashboard, Agents, the Library, Analytics, Activity, secrets). The same
 * switch as Settings → Organization; only for someone in an organization.
 * Its name shows from lg up; below, the icon alone. */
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

const menu = computed(() => [
  [{ label: 'Showing', type: 'label' as const }],
  [{ label: 'Personal', value: 'personal', icon: 'i-lucide-user' },
    ...orgs.value.map(o => ({ label: o.name, value: o.id, icon: 'i-lucide-building-2' }))
  ].map(i => ({
    label: i.label,
    icon: i.icon,
    type: 'checkbox' as const,
    checked: i.value === current.value,
    onSelect: () => choose(i.value)
  }))
])
</script>

<template>
  <UDropdownMenu
    v-if="orgs.length"
    :items="menu"
    :content="{ align: 'end', side: 'bottom' }"
    :ui="{ content: 'min-w-56' }"
  >
    <UButton
      :icon="current === 'personal' ? 'i-lucide-user' : 'i-lucide-building-2'"
      trailing-icon="i-lucide-chevron-down"
      color="neutral"
      variant="outline"
      size="sm"
      :loading="busy"
      :aria-label="`Showing ${currentName} — switch`"
      class="max-w-56"
      :ui="{ trailingIcon: 'hidden lg:inline-flex' }"
      data-testid="space-switch"
    >
      <span class="hidden lg:inline text-toned font-normal">Showing</span>
      <span class="hidden lg:inline truncate">{{ currentName }}</span>
    </UButton>
  </UDropdownMenu>
</template>
