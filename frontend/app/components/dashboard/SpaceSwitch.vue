<script setup lang="ts">
import { useDeselectOrgMutation, useMyOrgsQuery, useSwitchOrgMutation } from '~/queries/useOrg'
import { getErrorMessage } from '~/utils/error'

/** Which space the Dashboard (and the app) shows: yours, or one of your
 * organizations — the same switch as Settings → Organization. Only for
 * someone in at least one organization. */
const props = defineProps<{ orgId: string | null }>()

const toast = useToast()
const { data } = useMyOrgsQuery()
const orgs = computed(() => (data.value?.data ?? []).filter(o => o.is_active))
const items = computed(() => [{ label: 'Personal', value: 'personal' }, ...orgs.value.map(o => ({ label: o.name, value: o.id }))])
const switchOrg = useSwitchOrgMutation()
const deselect = useDeselectOrgMutation()
const busy = computed(() => switchOrg.isPending.value || deselect.isPending.value)

async function onChange(value: string) {
  if (value === (props.orgId ?? 'personal')) return
  try {
    if (value === 'personal') await deselect.mutateAsync()
    else await switchOrg.mutateAsync(value)
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t switch', description: getErrorMessage(err, ''), color: 'error' })
  }
}
</script>

<template>
  <USelect
    v-if="orgs.length"
    :model-value="orgId ?? 'personal'"
    :items="items"
    value-key="value"
    size="sm"
    icon="i-lucide-building-2"
    aria-label="Showing"
    :loading="busy"
    class="min-w-36 max-w-56"
    data-testid="dashboard-space"
    @update:model-value="onChange($event as string)"
  />
</template>
