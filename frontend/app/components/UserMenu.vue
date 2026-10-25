<script setup lang="ts">
import type { DropdownMenuItem } from '@nuxt/ui'
import type { ChipMenuItem } from '~/types/ui'
import { useUserQuery } from '~/queries/useUser'
import { useLogoutMutation } from '~/queries/useAuth'

defineProps<{
  collapsed?: boolean
}>()

const { mutate: logoutMutate } = useLogoutMutation()
const { data: userData } = useUserQuery()

const resolveAvatar = useAvatarUrl()
const user = computed(() => ({
  name: userData.value?.data?.name ?? 'User',
  avatar: {
    src: resolveAvatar(userData.value?.data?.avatar_url),
    alt: userData.value?.data?.name ?? 'U',
    // The initials when there's no picture: small text, so the darker shade (AA).
    ui: { fallback: 'text-default' }
  }
}))

const items = computed<DropdownMenuItem[][]>(() => ([[{
  type: 'label',
  label: user.value.name,
  avatar: user.value.avatar
}], [{
  label: 'Profile',
  icon: 'i-lucide-user',
  to: '/settings/profile'
}, {
  label: 'Organization',
  icon: 'i-lucide-building-2',
  to: '/settings/organization'
}, {
  label: 'Billing',
  icon: 'i-lucide-credit-card',
  to: '/settings/billing'
}, {
  label: 'API Keys',
  icon: 'i-lucide-key-round',
  to: '/settings/api-keys'
}, {
  label: 'Notifications',
  icon: 'i-lucide-bell',
  to: '/notifications'
}, {
  label: 'Settings',
  icon: 'i-lucide-settings',
  to: '/settings'
}], [{
  label: 'Log out',
  icon: 'i-lucide-log-out',
  onSelect: () => logoutMutate()
}]]))
</script>

<template>
  <UDropdownMenu
    :items="items"
    :content="{ align: 'center', collisionPadding: 12 }"
    :ui="{ content: collapsed ? 'w-48' : 'w-(--reka-dropdown-menu-trigger-width)' }"
  >
    <UButton
      v-bind="{
        ...user,
        label: collapsed ? undefined : user?.name,
        trailingIcon: collapsed ? undefined : 'i-lucide-chevrons-up-down'
      }"
      color="neutral"
      variant="ghost"
      block
      :square="collapsed"
      class="data-[state=open]:bg-elevated"
      :ui="{
        trailingIcon: 'text-dimmed'
      }"
    />

    <template #chip-leading="{ item }">
      <div class="inline-flex items-center justify-center shrink-0 size-5">
        <span
          v-if="(item as ChipMenuItem).chip"
          class="rounded-full ring ring-bg bg-(--chip-light) dark:bg-(--chip-dark) size-2"
          :style="{
            '--chip-light': `var(--color-${(item as ChipMenuItem).chip}-500)`,
            '--chip-dark': `var(--color-${(item as ChipMenuItem).chip}-400)`
          }"
        />
      </div>
    </template>
  </UDropdownMenu>
</template>
