<script setup lang="ts">
import { VALID_SCOPES } from '~/types/platform-key'

definePageMeta({ middleware: 'auth' })

const activeTab = ref('authentication')

const tabs = [
  { label: 'Authentication', value: 'authentication', icon: 'i-lucide-lock' },
  { label: 'Agents', value: 'agents', icon: 'i-lucide-bot' },
  { label: 'Runs', value: 'runs', icon: 'i-lucide-play-circle' }
]

const {
  baseUrl,
  curlExample,
  pythonExample,
  jsExample,
  errorResponsesExample,
  agentEndpoints,
  runEndpoints,
  METHOD_COLORS
} = useDeveloperExamples()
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
      <div class="max-w-4xl space-y-6">
        <!-- Hero -->
        <div class="rounded-xl border border-default bg-default p-5 sm:p-6">
          <div class="flex items-center gap-4">
            <div class="flex items-center justify-center size-12 rounded-xl bg-primary-50 dark:bg-primary-950/40 shrink-0">
              <UIcon
                name="i-lucide-terminal"
                class="size-6 text-primary"
              />
            </div>
            <div>
              <h2 class="text-lg font-bold">
                AgentForge REST API
              </h2>
              <p class="text-sm text-muted mt-0.5">
                Manage agents and trigger runs programmatically using your Platform API Key
              </p>
            </div>
          </div>
          <div class="mt-4 font-mono text-xs bg-gray-950 dark:bg-gray-950/90 border border-gray-800 dark:border-gray-800/60 text-gray-300 rounded-lg px-4 py-2.5">
            <span class="text-gray-500">Base URL:</span> <span class="text-emerald-400 font-semibold">{{ baseUrl }}</span>
          </div>
        </div>

        <!-- Tabs -->
        <UTabs
          v-model="activeTab"
          :items="tabs"
          class="w-full"
        />

        <!-- Authentication Section -->
        <div
          v-if="activeTab === 'authentication'"
          class="space-y-5"
        >
          <div class="rounded-xl border border-default bg-default p-5 space-y-5">
            <div>
              <h3 class="text-sm font-semibold mb-2">
                Authentication
              </h3>
              <p class="text-sm text-muted leading-relaxed">
                All API requests require a Platform API Key passed via the <code class="font-mono text-xs bg-muted/30 px-1.5 py-0.5 rounded">X-API-Key</code> header. Keys are scoped to specific permissions.
              </p>
            </div>

            <div>
              <h4 class="text-xs font-semibold uppercase tracking-wider text-muted mb-2">
                Example Request
              </h4>
              <DeveloperCodeBlock
                :code="curlExample"
                lang="bash"
              />
            </div>

            <div>
              <h4 class="text-xs font-semibold uppercase tracking-wider text-muted mb-2">
                Available Scopes
              </h4>
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <div
                  v-for="scope in VALID_SCOPES"
                  :key="scope"
                  class="flex items-center gap-2.5 rounded-lg border border-default px-3 py-2.5"
                >
                  <UIcon
                    name="i-lucide-shield-check"
                    class="size-4 text-primary shrink-0"
                  />
                  <code class="font-mono text-xs">{{ scope }}</code>
                </div>
              </div>
            </div>

            <div>
              <h4 class="text-xs font-semibold uppercase tracking-wider text-muted mb-2">
                Rate Limits
              </h4>
              <p class="text-sm text-muted">
                API key requests are limited to <span class="font-semibold text-default">60 requests per minute</span> per key. Exceeding this returns <code class="font-mono text-xs bg-muted/30 px-1.5 py-0.5 rounded">429 Too Many Requests</code>.
              </p>
            </div>

            <div>
              <h4 class="text-xs font-semibold uppercase tracking-wider text-muted mb-2">
                Error Responses
              </h4>
              <DeveloperCodeBlock
                :code="errorResponsesExample"
                lang="json"
              />
            </div>
          </div>

          <!-- Code Examples -->
          <div class="rounded-xl border border-default bg-default p-5 space-y-4">
            <h3 class="text-sm font-semibold">
              Code Examples
            </h3>

            <div>
              <h4 class="text-xs font-semibold text-muted mb-2">
                Python
              </h4>
              <DeveloperCodeBlock
                :code="pythonExample"
                lang="python"
              />
            </div>

            <div>
              <h4 class="text-xs font-semibold text-muted mb-2">
                JavaScript
              </h4>
              <DeveloperCodeBlock
                :code="jsExample"
                lang="javascript"
              />
            </div>
          </div>
        </div>

        <!-- Agents Section -->
        <div
          v-if="activeTab === 'agents'"
          class="space-y-4"
        >
          <DeveloperEndpointCard
            v-for="ep in agentEndpoints"
            :key="`${ep.method}-${ep.path}`"
            v-bind="ep"
            :method-colors="METHOD_COLORS"
          />
        </div>

        <!-- Runs Section -->
        <div
          v-if="activeTab === 'runs'"
          class="space-y-4"
        >
          <DeveloperEndpointCard
            v-for="ep in runEndpoints"
            :key="`${ep.method}-${ep.path}`"
            v-bind="ep"
            :method-colors="METHOD_COLORS"
          />
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
