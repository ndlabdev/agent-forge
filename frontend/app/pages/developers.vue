<script setup lang="ts">
import type { EndpointDef } from '~/types/ui'
import { useUserQuery } from '~/queries/useUser'

definePageMeta({ middleware: 'auth' })

// ── Tier gate ───────────────────────────────────────────────
const { data: userData } = useUserQuery()
const userTier = computed(() => userData.value?.data?.tier ?? 'free')
const tierBlocked = computed(() => userTier.value === 'free')

const {
  baseUrl,
  curlExample,
  pythonExample,
  jsExample,
  agentEndpoints,
  runEndpoints,
  chatEndpoints,
  batchEndpoints,
  workflowEndpoints,
  kbEndpoints,
  scheduleEndpoints,
  secretEndpoints,
  approvalEndpoints,
  streamingEndpoints
} = useDeveloperExamples()

const sections = [
  { id: 'overview', label: 'Overview', icon: 'i-lucide-book-open' },
  { id: 'authentication', label: 'Authentication', icon: 'i-lucide-lock' },
  { id: 'agents', label: 'Agents', icon: 'i-lucide-bot' },
  { id: 'runs', label: 'Runs', icon: 'i-lucide-play-circle' },
  { id: 'chat', label: 'Chat', icon: 'i-lucide-message-square-text' },
  { id: 'streaming', label: 'Streaming (WS)', icon: 'i-lucide-radio' },
  { id: 'batch', label: 'Batch', icon: 'i-lucide-layers' },
  { id: 'workflows', label: 'Workflows', icon: 'i-lucide-git-branch' },
  { id: 'knowledge-bases', label: 'Knowledge Bases', icon: 'i-lucide-book-open' },
  { id: 'schedules', label: 'Schedules', icon: 'i-lucide-clock' },
  { id: 'secrets', label: 'Secrets', icon: 'i-lucide-key' },
  { id: 'approvals', label: 'Approvals', icon: 'i-lucide-shield-check' }
]

interface EndpointSection {
  id: string
  label: string
  icon: string
  description: string
  endpoints: EndpointDef[]
}

const endpointSections: EndpointSection[] = [
  { id: 'agents', label: 'Agents', icon: 'i-lucide-bot', description: 'Create, manage, and configure AI agents', endpoints: agentEndpoints },
  { id: 'runs', label: 'Runs', icon: 'i-lucide-play-circle', description: 'Trigger agent runs, upload files, debug, re-run', endpoints: runEndpoints },
  { id: 'chat', label: 'Chat', icon: 'i-lucide-message-square-text', description: 'Multi-turn conversations with file attachments and live streaming', endpoints: chatEndpoints },
  { id: 'streaming', label: 'Streaming (WebSocket)', icon: 'i-lucide-radio', description: 'Real-time token streaming for runs and workflows. Auth via Sec-WebSocket-Protocol "bearer.<JWT>".', endpoints: streamingEndpoints },
  { id: 'batch', label: 'Batch runs', icon: 'i-lucide-layers', description: 'Bulk execution with credit estimate + cancel + export. Pro+ tier.', endpoints: batchEndpoints },
  { id: 'workflows', label: 'Workflows', icon: 'i-lucide-git-branch', description: 'Build and execute multi-step workflows', endpoints: workflowEndpoints },
  { id: 'knowledge-bases', label: 'Knowledge Bases', icon: 'i-lucide-book-open', description: 'Manage document collections for RAG', endpoints: kbEndpoints },
  { id: 'schedules', label: 'Schedules', icon: 'i-lucide-clock', description: 'Automate recurring agent tasks', endpoints: scheduleEndpoints },
  { id: 'secrets', label: 'Secrets', icon: 'i-lucide-key', description: 'Encrypted secrets resolved as {{NAME}} in custom-tool templates', endpoints: secretEndpoints },
  { id: 'approvals', label: 'Approvals', icon: 'i-lucide-shield-check', description: 'Human-in-the-loop tool execution approval workflow', endpoints: approvalEndpoints }
]

const activeSection = ref('overview')
const mobileNavOpen = ref(false)

function scrollToSection(id: string) {
  activeSection.value = id
  mobileNavOpen.value = false
  const el = document.getElementById(`section-${id}`)
  el?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

const activeSectionLabel = computed(() =>
  sections.find(s => s.id === activeSection.value)?.label ?? 'Overview'
)
</script>

<template>
  <UDashboardPanel id="developers">
    <template #header>
      <UDashboardNavbar title="API Documentation">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            to="/settings/developer"
            icon="i-lucide-key-round"
            size="sm"
            variant="outline"
            color="neutral"
          >
            Manage Keys
          </UButton>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <!-- Tier gate: Pro+ required -->
      <div
        v-if="tierBlocked"
        class="flex flex-col items-center justify-center gap-3 rounded-xl border border-default bg-muted/20 p-8 text-center"
      >
        <UIcon
          name="i-lucide-lock"
          class="size-8 text-muted"
        />
        <div>
          <p class="text-sm font-semibold">
            Upgrade to Pro
          </p>
          <p class="text-xs text-muted mt-1">
            Access the REST API with scoped platform keys.
          </p>
        </div>
        <UButton
          to="/settings/billing"
          size="sm"
          color="primary"
        >
          View Plans
        </UButton>
      </div>

      <div
        v-else
        class="flex gap-0 lg:gap-8 max-w-6xl"
      >
        <!-- Desktop Sidebar Navigation -->
        <nav class="hidden lg:block w-56 shrink-0">
          <div class="sticky top-4 space-y-1">
            <p class="text-[11px] font-semibold uppercase tracking-widest text-muted px-3 mb-2">
              Navigation
            </p>
            <button
              v-for="section in sections"
              :key="section.id"
              class="group flex items-center gap-2.5 w-full rounded-lg px-3 py-2 text-sm transition-all duration-150"
              :class="activeSection === section.id
                ? 'bg-primary/10 text-primary font-medium'
                : 'text-muted hover:text-default hover:bg-muted/50'"
              @click="scrollToSection(section.id)"
            >
              <UIcon
                :name="section.icon"
                class="size-4 shrink-0 transition-colors"
                :class="activeSection === section.id ? 'text-primary' : 'text-muted group-hover:text-default'"
              />
              {{ section.label }}
            </button>
          </div>
        </nav>

        <!-- Mobile Section Picker -->
        <div class="lg:hidden fixed bottom-4 left-1/2 -translate-x-1/2 z-50">
          <div class="relative">
            <button
              class="flex items-center gap-2 bg-default border border-default shadow-lg rounded-full px-4 py-2.5 text-sm font-medium"
              @click="mobileNavOpen = !mobileNavOpen"
            >
              <UIcon
                name="i-lucide-menu"
                class="size-4"
              />
              {{ activeSectionLabel }}
              <UIcon
                name="i-lucide-chevron-up"
                class="size-3.5 text-muted transition-transform"
                :class="mobileNavOpen ? 'rotate-180' : ''"
              />
            </button>
            <Transition
              enter-active-class="transition duration-150 ease-out"
              enter-from-class="opacity-0 translate-y-2"
              enter-to-class="opacity-100 translate-y-0"
              leave-active-class="transition duration-100 ease-in"
              leave-from-class="opacity-100 translate-y-0"
              leave-to-class="opacity-0 translate-y-2"
            >
              <div
                v-if="mobileNavOpen"
                class="absolute bottom-full mb-2 left-1/2 -translate-x-1/2 w-52 bg-default border border-default rounded-xl shadow-xl overflow-hidden"
              >
                <button
                  v-for="section in sections"
                  :key="section.id"
                  class="flex items-center gap-2.5 w-full px-4 py-2.5 text-sm transition-colors"
                  :class="activeSection === section.id
                    ? 'bg-primary/10 text-primary font-medium'
                    : 'text-muted hover:text-default hover:bg-muted/50'"
                  @click="scrollToSection(section.id)"
                >
                  <UIcon
                    :name="section.icon"
                    class="size-4 shrink-0"
                  />
                  {{ section.label }}
                </button>
              </div>
            </Transition>
          </div>
        </div>

        <!-- Main Content -->
        <div class="flex-1 min-w-0 space-y-10 pb-20 lg:pb-8">
          <!-- Overview Section -->
          <section id="section-overview">
            <DeveloperOverviewSection
              :base-url="baseUrl"
              :endpoint-sections="endpointSections"
              @navigate="scrollToSection"
            />
          </section>

          <!-- Authentication Section -->
          <section id="section-authentication">
            <DeveloperAuthSection
              :curl-example="curlExample"
              :python-example="pythonExample"
              :js-example="jsExample"
            />
          </section>

          <!-- Endpoint Sections -->
          <section
            v-for="es in endpointSections"
            :id="`section-${es.id}`"
            :key="es.id"
          >
            <DeveloperEndpointSection
              :label="es.label"
              :icon="es.icon"
              :description="es.description"
              :endpoints="es.endpoints"
            />
          </section>
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
