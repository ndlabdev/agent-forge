<script setup lang="ts">
import type { UserOut } from '~/types/user'

const props = defineProps<{
  user: UserOut
}>()

const emit = defineEmits<{
  edit: []
}>()

const TIER_MAP = Object.freeze({
  free: { label: 'Free', icon: 'i-lucide-circle-user', color: 'neutral' as const },
  pro: { label: 'Pro', icon: 'i-lucide-crown', color: 'primary' as const },
  business: { label: 'Business', icon: 'i-lucide-gem', color: 'info' as const }
})

type TierKey = keyof typeof TIER_MAP
const tier = computed(() => TIER_MAP[(props.user.tier as TierKey) ?? 'free'] ?? TIER_MAP.free)
</script>

<template>
  <div class="flex items-center gap-4 sm:gap-5">
    <div class="relative shrink-0">
      <UAvatar
        :alt="user.name ?? 'U'"
        size="3xl"
        :ui="{ root: 'ring-2 ring-default' }"
      />
      <span
        v-if="user.is_verified"
        class="absolute -bottom-0.5 -right-0.5 flex items-center justify-center size-5.5 rounded-full bg-green-500 ring-2 ring-[var(--ui-bg)]"
      >
        <UIcon
          name="i-lucide-check"
          class="size-3 text-white"
        />
      </span>
    </div>

    <div class="flex-1 min-w-0">
      <div class="flex items-center gap-2">
        <h1 class="text-lg font-semibold truncate">
          {{ user.name ?? 'Unnamed User' }}
        </h1>
        <UBadge
          :color="tier.color"
          variant="subtle"
          size="xs"
          class="capitalize shrink-0"
        >
          <UIcon
            :name="tier.icon"
            class="size-3 mr-0.5"
          />
          {{ tier.label }}
        </UBadge>
      </div>
      <p class="text-sm text-muted truncate mt-0.5">
        {{ user.email }}
      </p>
    </div>

    <UButton
      label="Edit Profile"
      color="neutral"
      variant="outline"
      size="xs"
      class="shrink-0 hidden sm:inline-flex"
      @click="emit('edit')"
    />
    <UButton
      icon="i-lucide-pencil"
      color="neutral"
      variant="outline"
      size="xs"
      class="shrink-0 sm:hidden"
      @click="emit('edit')"
    />
  </div>
</template>
