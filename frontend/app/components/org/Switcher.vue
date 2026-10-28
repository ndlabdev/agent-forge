<script setup lang="ts">
import type { OrgWithRoleOut } from '~/types/org'
import { useMyOrgsQuery, useSwitchOrgMutation, useDeselectOrgMutation } from '~/queries/useOrg'
import { useUserQuery } from '~/queries/useUser'
import { getErrorMessage } from '~/utils/error'

const emit = defineEmits<{
  createNew: []
}>()

const toast = useToast()
const { data: userData } = useUserQuery()
const { data: orgsData, isLoading } = useMyOrgsQuery()
const { mutateAsync: switchOrg, isPending: switching } = useSwitchOrgMutation()
const { mutateAsync: deselectOrg, isPending: deselecting } = useDeselectOrgMutation()

const activeOrgId = computed(() => userData.value?.data?.active_org_id)
const orgs = computed(() => orgsData.value?.data ?? [])
const isPending = computed(() => switching.value || deselecting.value)

async function onSwitch(org: OrgWithRoleOut) {
  if (org.id === activeOrgId.value) return
  try {
    await switchOrg(org.id)
    toast.add({ title: `Switched to ${org.name}`, color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to switch', description: getErrorMessage(err), color: 'error' })
  }
}

async function onDeselect() {
  if (!activeOrgId.value) return
  try {
    await deselectOrg()
    toast.add({ title: 'Switched to personal account', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to switch', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <div
    v-if="isLoading"
    class="space-y-2"
  >
    <USkeleton
      v-for="i in 2"
      :key="i"
      class="h-16 rounded-xl"
    />
  </div>

  <div
    v-else
    class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden"
  >
    <!-- Personal account -->
    <div
      class="flex items-center gap-3.5 px-4 py-3.5 transition-colors cursor-pointer"
      :class="[
        !activeOrgId ? 'bg-primary-50/50 dark:bg-primary-950/20' : 'hover:bg-muted/30',
        isPending && 'opacity-50 pointer-events-none'
      ]"
      role="button"
      tabindex="0"
      @click="onDeselect"
      @keydown.enter="onDeselect"
    >
      <div
        class="flex items-center justify-center size-10 rounded-lg shrink-0"
        :class="!activeOrgId
          ? 'bg-primary-100 dark:bg-primary-900/40'
          : 'bg-muted/60'"
      >
        <UIcon
          name="i-lucide-user"
          class="size-4.5"
          :class="!activeOrgId ? 'text-primary' : 'text-muted'"
        />
      </div>
      <div class="flex-1 min-w-0">
        <p class="text-sm font-medium">
          Personal Account
        </p>
        <p class="text-xs text-muted">
          Your private workspace
        </p>
      </div>
      <UIcon
        v-if="!activeOrgId"
        name="i-lucide-circle-check-big"
        class="size-5 text-primary shrink-0"
      />
    </div>

    <!-- Org list -->
    <div
      v-for="org in orgs"
      :key="org.id"
      class="flex items-center gap-3.5 px-4 py-3.5 transition-colors cursor-pointer"
      :class="[
        org.id === activeOrgId ? 'bg-primary-50/50 dark:bg-primary-950/20' : 'hover:bg-muted/30',
        isPending && 'opacity-50 pointer-events-none'
      ]"
      role="button"
      tabindex="0"
      @click="onSwitch(org)"
      @keydown.enter="onSwitch(org)"
    >
      <div
        class="flex items-center justify-center size-10 rounded-lg shrink-0"
        :class="org.id === activeOrgId
          ? 'bg-primary-100 dark:bg-primary-900/40'
          : 'bg-muted/60'"
      >
        <UIcon
          name="i-lucide-building-2"
          class="size-4.5"
          :class="org.id === activeOrgId ? 'text-primary' : 'text-muted'"
        />
      </div>
      <div class="flex-1 min-w-0">
        <p class="text-sm font-medium truncate">
          {{ org.name }}
        </p>
        <div class="flex items-center gap-1.5 mt-0.5">
          <UBadge
            :color="org.role === 'owner' ? 'primary' : 'neutral'"
            variant="subtle"
            size="sm"
          >
            {{ org.role }}
          </UBadge>
          <span class="text-xs text-muted capitalize">{{ org.tier }}</span>
        </div>
      </div>
      <UIcon
        v-if="org.id === activeOrgId"
        name="i-lucide-circle-check-big"
        class="size-5 text-primary shrink-0"
      />
    </div>

    <!-- Create new org row -->
    <div
      class="flex items-center gap-3.5 px-4 py-3.5 transition-colors cursor-pointer hover:bg-muted/30"
      role="button"
      tabindex="0"
      @click="emit('createNew')"
      @keydown.enter="emit('createNew')"
    >
      <div class="flex items-center justify-center size-10 rounded-lg shrink-0 border-2 border-dashed border-default">
        <UIcon
          name="i-lucide-plus"
          class="size-4.5 text-muted"
        />
      </div>
      <div class="flex-1 min-w-0">
        <p class="text-sm font-medium text-muted">
          Create New Organization
        </p>
      </div>
    </div>
  </div>
</template>
