<script setup lang="ts">
import type { GuideId } from '~/utils/openapi'
import { useApiBase, useDeveloperSpecQuery } from '~/queries/useDeveloper'
import { useUserQuery } from '~/queries/useUser'
import { GUIDES, readSpec } from '~/utils/openapi'
import { getErrorMessage } from '~/utils/error'

definePageMeta({ middleware: 'auth' })

// docs/DEVELOPERS_PLAN.md (direction A + B's guides): the guides, then the
// reference, read from the API's own spec — what a key may call, with its
// scopes — so the page can't drift from the API. ?guide= or ?op= in the URL.
const route = useRoute()
const router = useRouter()
const base = useApiBase()

const { data: userData } = useUserQuery()
const tierBlocked = computed(() => (userData.value?.data?.tier ?? 'free') === 'free')

const { data: spec, isLoading, isError, error, refetch } = useDeveloperSpecQuery()
const groups = computed(() => (spec.value ? readSpec(spec.value as never) : []))

const opSlug = computed(() => (typeof route.query.op === 'string' ? route.query.op : undefined))
const op = computed(() => groups.value.flatMap(g => g.ops).find(o => o.slug === opSlug.value))
const guide = computed<GuideId>(() => {
  const g = route.query.guide
  return typeof g === 'string' && GUIDES.some(x => x.id === g) ? g as GuideId : 'quickstart'
})

const navOpen = ref(false)
function show(query: Record<string, string>) {
  navOpen.value = false
  router.push({ query })
  if (import.meta.client) document.getElementById('developers-main')?.scrollIntoView({ block: 'start' })
}

function download() {
  if (!spec.value) return
  const url = URL.createObjectURL(new Blob([JSON.stringify(spec.value, null, 2)], { type: 'application/json' }))
  const a = document.createElement('a')
  a.href = url
  a.download = 'heedpilot-openapi.json'
  a.click()
  URL.revokeObjectURL(url)
}

const where = computed(() => (op.value ? op.value.title : GUIDES.find(g => g.id === guide.value)?.label ?? ''))
</script>

<template>
  <UDashboardPanel id="developers">
    <template #header>
      <UDashboardNavbar>
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #title>
          <div class="min-w-0">
            <h1 class="text-lg font-semibold leading-tight">
              Developers
            </h1>
            <p class="text-xs text-toned truncate">
              Base URL <code class="font-mono">{{ base }}</code>
            </p>
          </div>
        </template>
        <template #right>
          <UButton
            to="/settings/developer"
            icon="i-lucide-key-round"
            size="sm"
            variant="outline"
            color="neutral"
            label="API keys"
          />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <UEmpty
        v-if="tierBlocked"
        icon="i-lucide-lock"
        title="API keys come with Pro and Business"
        description="Call your agents from your own code, CI or other apps with scoped keys."
        :actions="[{ label: 'See plans', to: '/settings/billing' }]"
      />

      <UAlert
        v-else-if="isError"
        color="error"
        variant="subtle"
        icon="i-lucide-circle-x"
        title="Couldn't load the API reference"
        :description="getErrorMessage(error, '')"
        :actions="[{ label: 'Try again', color: 'neutral', variant: 'outline', onClick: () => { refetch() } }]"
      />

      <div
        v-else
        class="primary-aa w-full max-w-7xl mx-auto grid gap-8 lg:grid-cols-[16rem_minmax(0,1fr)] items-start"
      >
        <!-- On a phone: the contents behind one button -->
        <div class="lg:hidden">
          <UButton
            color="neutral"
            variant="outline"
            icon="i-lucide-menu"
            :label="where || 'Contents'"
            trailing-icon="i-lucide-chevron-down"
            class="w-full justify-between"
            :aria-expanded="navOpen"
            @click="navOpen = !navOpen"
          />
          <DeveloperNav
            v-if="navOpen"
            class="mt-3 rounded-xl border border-default p-3"
            :groups="groups"
            :guide="op ? undefined : guide"
            :op="opSlug"
            @guide="show({ guide: $event })"
            @op="show({ op: $event })"
            @download="download"
          />
        </div>
        <DeveloperNav
          class="hidden lg:block lg:sticky lg:top-4 lg:max-h-[calc(100vh-8rem)] lg:overflow-y-auto pe-1"
          :groups="groups"
          :guide="op ? undefined : guide"
          :op="opSlug"
          @guide="show({ guide: $event })"
          @op="show({ op: $event })"
          @download="download"
        />

        <main
          id="developers-main"
          class="min-w-0 scroll-mt-4"
        >
          <div
            v-if="isLoading"
            class="space-y-4"
            aria-busy="true"
          >
            <USkeleton class="h-8 w-80 rounded" />
            <USkeleton class="h-40 rounded-xl" />
          </div>
          <DeveloperOperation
            v-else-if="op"
            :key="op.slug"
            :op="op"
            :base="base"
          />
          <DeveloperGuide
            v-else
            :id="guide"
            :base="base"
            :groups="groups"
            @open="show({ op: $event })"
          />
        </main>
      </div>
    </template>
  </UDashboardPanel>
</template>
