<script setup lang="ts">
import { useUserQuery } from '~/queries/useUser'
import { useCreditsQuery } from '~/queries/useCredits'

definePageMeta({ middleware: 'auth' })

const { data: userData, isLoading } = useUserQuery()
const { data: credits } = useCreditsQuery()

const user = computed(() => userData.value?.data)

const tierConfig: Record<string, { color: string; icon: string; bg: string }> = {
  free: { color: 'text-gray-600 dark:text-gray-400', icon: 'i-lucide-user', bg: 'bg-gray-100 dark:bg-gray-800' },
  pro: { color: 'text-blue-600 dark:text-blue-400', icon: 'i-lucide-crown', bg: 'bg-blue-100 dark:bg-blue-900/30' },
  business: { color: 'text-violet-600 dark:text-violet-400', icon: 'i-lucide-gem', bg: 'bg-violet-100 dark:bg-violet-900/30' }
}

const currentTier = computed(() => tierConfig[user.value?.tier ?? 'free'] ?? tierConfig.free)

const profileFields = computed(() => {
  if (!user.value) return []
  return [
    { label: 'Email', value: user.value.email, icon: 'i-lucide-mail' },
    { label: 'Member since', value: new Date(user.value.created_at).toLocaleDateString('en-US', { month: 'long', year: 'numeric' }), icon: 'i-lucide-calendar' },
    { label: 'Verification', value: user.value.is_verified ? 'Verified' : 'Not verified', icon: 'i-lucide-shield-check', badgeColor: user.value.is_verified ? 'success' as const : 'warning' as const }
  ]
})

const quickLinks = [
  { to: '/settings/profile', label: 'Edit Profile', description: 'Update your display name', icon: 'i-lucide-pencil', iconColor: 'text-primary-600 dark:text-primary-400', bg: 'bg-primary-50 dark:bg-primary-950/30', border: 'border-primary-200/60 dark:border-primary-800/50' },
  { to: '/settings/security', label: 'Change Password', description: 'Update your password', icon: 'i-lucide-lock', iconColor: 'text-red-600 dark:text-red-400', bg: 'bg-red-50 dark:bg-red-950/30', border: 'border-red-200/60 dark:border-red-800/50' },
  { to: '/settings/billing', label: 'Billing', description: 'Manage credits & plan', icon: 'i-lucide-credit-card', iconColor: 'text-amber-600 dark:text-amber-400', bg: 'bg-amber-50 dark:bg-amber-950/30', border: 'border-amber-200/60 dark:border-amber-800/50' },
  { to: '/settings/api-keys', label: 'API Keys', description: 'Bring your own Anthropic key', icon: 'i-lucide-key', iconColor: 'text-green-600 dark:text-green-400', bg: 'bg-green-50 dark:bg-green-950/30', border: 'border-green-200/60 dark:border-green-800/50' },
  { to: '/agents', label: 'My Agents', description: 'View & manage agents', icon: 'i-lucide-bot', iconColor: 'text-blue-600 dark:text-blue-400', bg: 'bg-blue-50 dark:bg-blue-950/30', border: 'border-blue-200/60 dark:border-blue-800/50' }
]
</script>

<template>
  <UDashboardPanel id="settings">
    <template #header>
      <UDashboardNavbar title="Settings">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="max-w-3xl space-y-6 sm:space-y-8">
        <!-- Loading skeleton -->
        <div
          v-if="isLoading"
          class="space-y-6"
        >
          <USkeleton class="h-40 sm:h-48 rounded-2xl" />
          <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <USkeleton
              v-for="i in 3"
              :key="i"
              class="h-20 rounded-xl"
            />
          </div>
          <USkeleton class="h-40 rounded-xl" />
        </div>

        <template v-else-if="user">
          <!-- Profile Hero -->
          <div class="relative overflow-hidden rounded-2xl bg-linear-to-br from-gray-900 to-gray-700 dark:from-gray-800 dark:to-gray-950 p-6 sm:p-8">
            <div class="absolute -top-16 -right-16 w-48 h-48 bg-white/5 rounded-full blur-2xl" />
            <div class="absolute bottom-0 left-1/4 w-36 h-36 bg-primary-500/10 rounded-full blur-xl" />

            <div class="relative z-10 flex flex-col sm:flex-row items-start sm:items-center gap-4 sm:gap-5">
              <UAvatar
                :alt="user.name ?? 'U'"
                size="3xl"
                :ui="{ root: 'ring-4 ring-white/20' }"
              />
              <div class="flex-1 min-w-0">
                <h1 class="text-xl sm:text-2xl font-bold text-white truncate">
                  {{ user.name ?? 'Unnamed User' }}
                </h1>
                <p class="text-sm text-white/60 mt-1 truncate">
                  {{ user.email }}
                </p>
                <div class="flex flex-wrap items-center gap-2 mt-3">
                  <span
                    class="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold capitalize"
                    :class="[currentTier.bg, currentTier.color]"
                  >
                    <UIcon
                      :name="currentTier.icon"
                      class="w-3.5 h-3.5"
                    />
                    {{ user.tier }} plan
                  </span>
                  <span
                    v-if="user.is_verified"
                    class="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-medium bg-emerald-500/20 text-emerald-300"
                  >
                    <UIcon
                      name="i-lucide-check-circle"
                      class="w-3 h-3"
                    />
                    Verified
                  </span>
                </div>
              </div>
            </div>
          </div>

          <!-- Stats Row -->
          <div class="grid grid-cols-1 sm:grid-cols-3 gap-3 sm:gap-4">
            <NuxtLink
              to="/settings/billing"
              class="flex items-center gap-4 rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4 transition-all hover:shadow-md hover:border-amber-300 dark:hover:border-amber-700"
            >
              <div class="flex items-center justify-center w-11 h-11 rounded-xl bg-amber-100 dark:bg-amber-900/30 shrink-0">
                <UIcon
                  name="i-lucide-coins"
                  class="w-5 h-5 text-amber-600 dark:text-amber-400"
                />
              </div>
              <div>
                <p class="text-2xl font-bold leading-none tabular-nums">
                  {{ credits ?? 0 }}
                </p>
                <p class="text-xs text-muted mt-1">
                  Credits
                </p>
              </div>
            </NuxtLink>

            <div class="flex items-center gap-4 rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4">
              <div
                class="flex items-center justify-center w-11 h-11 rounded-xl shrink-0"
                :class="currentTier.bg"
              >
                <UIcon
                  :name="currentTier.icon"
                  class="w-5 h-5"
                  :class="currentTier.color"
                />
              </div>
              <div>
                <p class="text-2xl font-bold leading-none capitalize">
                  {{ user.tier }}
                </p>
                <p class="text-xs text-muted mt-1">
                  Plan
                </p>
              </div>
            </div>

            <div class="flex items-center gap-4 rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4">
              <div class="flex items-center justify-center w-11 h-11 rounded-xl bg-green-100 dark:bg-green-900/30 shrink-0">
                <UIcon
                  name="i-lucide-calendar"
                  class="w-5 h-5 text-green-600 dark:text-green-400"
                />
              </div>
              <div>
                <p class="text-2xl font-bold leading-none">
                  {{ new Date(user.created_at).toLocaleDateString('en-US', { month: 'short', year: '2-digit' }) }}
                </p>
                <p class="text-xs text-muted mt-1">
                  Joined
                </p>
              </div>
            </div>
          </div>

          <!-- Account Details -->
          <div>
            <h2 class="text-base font-semibold mb-3 sm:mb-4">
              Account Details
            </h2>
            <div class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 divide-y divide-gray-100 dark:divide-gray-800">
              <div
                v-for="field in profileFields"
                :key="field.label"
                class="flex items-center justify-between px-4 sm:px-5 py-3.5 sm:py-4"
              >
                <div class="flex items-center gap-3 min-w-0">
                  <UIcon
                    :name="field.icon"
                    class="w-4 h-4 text-muted shrink-0"
                  />
                  <span class="text-sm text-muted">{{ field.label }}</span>
                </div>
                <UBadge
                  v-if="field.badgeColor"
                  :color="field.badgeColor"
                  variant="subtle"
                  size="sm"
                >
                  {{ field.value }}
                </UBadge>
                <span
                  v-else
                  class="text-sm font-medium truncate ml-4"
                >
                  {{ field.value }}
                </span>
              </div>
            </div>
          </div>

          <!-- Quick Links -->
          <div>
            <h2 class="text-base font-semibold mb-3 sm:mb-4">
              Quick Links
            </h2>
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <NuxtLink
                v-for="link in quickLinks"
                :key="link.to"
                :to="link.to"
                class="flex items-center gap-3.5 rounded-xl border p-4 transition-all hover:shadow-md"
                :class="[link.bg, link.border]"
              >
                <div class="flex items-center justify-center w-10 h-10 rounded-lg bg-white dark:bg-gray-800 shadow-sm shrink-0">
                  <UIcon
                    :name="link.icon"
                    class="w-5 h-5"
                    :class="link.iconColor"
                  />
                </div>
                <div>
                  <p class="text-sm font-semibold">
                    {{ link.label }}
                  </p>
                  <p class="text-xs text-muted">
                    {{ link.description }}
                  </p>
                </div>
              </NuxtLink>
            </div>
          </div>
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>
