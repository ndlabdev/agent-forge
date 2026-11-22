<script setup lang="ts">
import type { AppCategory, AppEntry } from '~/types/mcp-server'
import { getErrorMessage } from '~/utils/error'
import { APP_CATEGORIES, COMING_LATER, rememberReturn } from '~/utils/apps'

definePageMeta({ middleware: 'auth' })

// The Apps page (docs/CONNECTIONS_PLAN.md U1): the apps agents can work in,
// connected in a click. Reading happens on its own; anything that changes
// data asks first. MCP servers and custom tools stay under "Advanced".
const route = useRoute()
const toast = useToast()
const { data, isLoading, isError, error, refetch } = useAppsQuery()
const connect = useConnectAppMutation()

const apps = computed(() => data.value?.data.apps ?? [])
const can = computed(() => data.value?.data.can_connect ?? { personal: false, org: false, org_name: null })
const canConnect = computed(() => can.value.personal || can.value.org)

// Whose connection a new one is: the organization's when it's the one shown
// and you may add its apps, else yours.
const forOrg = ref(false)
watch(can, (c) => {
  forOrg.value = c.org && !c.personal ? true : forOrg.value && c.org
}, { immediate: true })

const category = ref<AppCategory | 'all'>('all')
const search = ref('')
const categories = computed(() => [
  { label: 'All', value: 'all' as const },
  ...(Object.entries(APP_CATEGORIES) as [AppCategory, string][])
    .filter(([key]) => apps.value.some(a => a.category === key))
    .map(([value, label]) => ({ label, value }))
])
const shown = computed(() => {
  const q = search.value.trim().toLowerCase()
  return apps.value.filter(a => (category.value === 'all' || a.category === category.value)
    && (!q || `${a.name} ${a.description}`.toLowerCase().includes(q)))
})
const connected = computed(() => shown.value.filter(a => a.connections.length))
const toAdd = computed(() => shown.value.filter(a => !a.connections.length && a.available))
const notSetUp = computed(() => shown.value.filter(a => !a.connections.length && !a.available))

const connecting = ref<string | null>(null)

async function connectApp(app: AppEntry) {
  connecting.value = app.key
  try {
    const res = await connect.mutateAsync({ key: app.key, org: forOrg.value })
    if (res.data.authorization_url) {
      // Back from signing in, the Apps page shows its tools to turn on.
      window.location.assign(res.data.authorization_url)
      return
    }
    await navigateTo(`/apps/${app.key}?setup=1`)
  } catch (err: unknown) {
    toast.add({ title: `Couldn't connect ${app.name}`, description: getErrorMessage(err), color: 'error' })
  } finally {
    connecting.value = null
  }
}

// Sent here from an agent or a Gallery listing: offer the way back afterwards.
onMounted(() => {
  const back = route.query.return
  if (typeof back === 'string') rememberReturn(back)
})
</script>

<template>
  <UDashboardPanel id="apps">
    <template #header>
      <AppNavbar title="Apps">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UDropdownMenu
            :items="[[
              { label: 'MCP servers', icon: 'i-lucide-server', to: '/mcp-servers' },
              { label: 'Custom tools', icon: 'i-lucide-wrench', to: '/custom-tools' }
            ]]"
          >
            <UButton
              label="Advanced"
              color="neutral"
              variant="outline"
              size="sm"
              trailing-icon="i-lucide-chevron-down"
            />
          </UDropdownMenu>
        </template>
      </AppNavbar>
    </template>

    <template #body>
      <div class="primary-aa space-y-6">
        <p class="max-w-3xl text-sm text-toned">
          Connect the apps your team works in, and your agents can work there too. Reading happens on its own; anything that changes data waits for your yes — you can change that per action.
        </p>

        <div
          v-if="data && !canConnect"
          class="flex flex-wrap items-center gap-3 rounded-xl border border-default bg-muted/20 p-4"
          data-testid="apps-plan"
        >
          <UIcon
            name="i-lucide-lock"
            class="size-5 text-toned"
          />
          <p class="flex-1 min-w-56 text-sm">
            Apps come with the Pro and Business plans<template v-if="can.org_name">
              — or ask an owner or admin of {{ can.org_name }} to connect them for the organization
            </template>.
          </p>
          <UButton
            to="/settings/billing"
            size="sm"
            label="View plans"
          />
        </div>

        <div class="flex flex-wrap items-center gap-3">
          <UInput
            v-model="search"
            icon="i-lucide-search"
            placeholder="Search apps"
            size="sm"
            class="w-56"
            aria-label="Search apps"
          />
          <div
            class="flex flex-wrap gap-1.5"
            role="group"
            aria-label="Category"
          >
            <UButton
              v-for="c in categories"
              :key="c.value"
              size="xs"
              :color="category === c.value ? 'primary' : 'neutral'"
              :variant="category === c.value ? 'solid' : 'outline'"
              :label="c.label"
              :aria-pressed="category === c.value"
              @click="category = c.value"
            />
          </div>
          <div
            v-if="can.personal && can.org"
            class="ml-auto flex items-center gap-2 text-sm"
          >
            <span class="text-toned">Connect for</span>
            <UFieldGroup size="xs">
              <UButton
                label="You"
                :color="!forOrg ? 'primary' : 'neutral'"
                :variant="!forOrg ? 'solid' : 'outline'"
                :aria-pressed="!forOrg"
                @click="forOrg = false"
              />
              <UButton
                :label="can.org_name ?? 'Organization'"
                :color="forOrg ? 'primary' : 'neutral'"
                :variant="forOrg ? 'solid' : 'outline'"
                :aria-pressed="forOrg"
                @click="forOrg = true"
              />
            </UFieldGroup>
          </div>
        </div>

        <div
          v-if="isLoading"
          class="grid gap-3 sm:grid-cols-2 xl:grid-cols-3"
        >
          <USkeleton
            v-for="i in 6"
            :key="i"
            class="h-36 rounded-xl"
          />
        </div>
        <UAlert
          v-else-if="isError"
          color="error"
          variant="subtle"
          title="Couldn't load apps"
          :description="getErrorMessage(error)"
          :actions="[{ label: 'Try again', color: 'neutral', variant: 'outline', onClick: () => { refetch() } }]"
        />

        <template v-else>
          <section
            v-if="connected.length"
            aria-labelledby="apps-connected"
            class="space-y-3"
          >
            <h2
              id="apps-connected"
              class="text-xs font-semibold uppercase tracking-wide text-toned"
            >
              Connected
            </h2>
            <div class="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
              <AppsTile
                v-for="app in connected"
                :key="app.key"
                :app="app"
                :can-connect="canConnect"
              />
            </div>
          </section>

          <section
            v-if="toAdd.length"
            aria-labelledby="apps-add"
            class="space-y-3"
          >
            <h2
              id="apps-add"
              class="text-xs font-semibold uppercase tracking-wide text-toned"
            >
              Add an app
            </h2>
            <div class="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
              <AppsTile
                v-for="app in toAdd"
                :key="app.key"
                :app="app"
                :can-connect="canConnect"
                :connecting="connecting === app.key"
                @connect="connectApp(app)"
              />
            </div>
          </section>

          <section
            v-if="notSetUp.length || (category === 'all' && !search)"
            aria-labelledby="apps-later"
            class="space-y-3"
          >
            <h2
              id="apps-later"
              class="text-xs font-semibold uppercase tracking-wide text-toned"
            >
              Coming soon
            </h2>
            <div class="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
              <AppsTile
                v-for="app in notSetUp"
                :key="app.key"
                :app="app"
                :can-connect="canConnect"
              />
              <template v-if="category === 'all' && !search">
                <article
                  v-for="later in COMING_LATER"
                  :key="later.name"
                  class="flex flex-col gap-3 rounded-xl border border-dashed border-default p-4"
                >
                  <div class="flex items-center gap-3">
                    <span class="flex size-10 shrink-0 items-center justify-center rounded-lg bg-elevated">
                      <UIcon
                        :name="later.icon"
                        class="size-5 text-toned"
                        aria-hidden="true"
                      />
                    </span>
                    <h3 class="font-semibold">
                      {{ later.name }}
                    </h3>
                  </div>
                  <p class="text-sm text-toned text-pretty">
                    {{ later.why }}
                  </p>
                </article>
              </template>
            </div>
          </section>

          <p
            v-if="!connected.length && !toAdd.length && !notSetUp.length"
            class="text-sm text-toned"
          >
            No app matches “{{ search }}”.
          </p>
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>
