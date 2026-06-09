<script setup lang="ts">
import type { PlatformKeyScope } from '~/types/platform-key'

interface Props {
  curlExample: string
  pythonExample: string
  jsExample: string
}

defineProps<Props>()

const codeTab = ref('curl')
const codeTabs = [
  { label: 'cURL', value: 'curl', icon: 'i-lucide-terminal' },
  { label: 'Python', value: 'python', icon: 'i-lucide-file-code' },
  { label: 'JavaScript', value: 'js', icon: 'i-lucide-braces' }
]

const codeLangs: Record<string, 'bash' | 'python' | 'javascript'> = {
  curl: 'bash',
  python: 'python',
  js: 'javascript'
}

const scopeGroups: { label: string, scopes: { key: PlatformKeyScope, label: string }[] }[] = [
  {
    label: 'Agents',
    scopes: [
      { key: 'agents:read', label: 'Read Agents' },
      { key: 'agents:write', label: 'Write Agents' }
    ]
  },
  {
    label: 'Runs',
    scopes: [
      { key: 'runs:read', label: 'Read Runs' },
      { key: 'runs:create', label: 'Create Runs' }
    ]
  },
  {
    label: 'Workflows',
    scopes: [
      { key: 'workflows:read', label: 'Read Workflows' },
      { key: 'workflows:write', label: 'Write Workflows' },
      { key: 'workflows:run', label: 'Run Workflows' }
    ]
  },
  {
    label: 'Knowledge Bases',
    scopes: [
      { key: 'kb:read', label: 'Read KB' },
      { key: 'kb:write', label: 'Write KB' }
    ]
  },
  {
    label: 'Schedules',
    scopes: [
      { key: 'schedules:read', label: 'Read Schedules' },
      { key: 'schedules:write', label: 'Write Schedules' }
    ]
  },
  {
    label: 'Chat',
    scopes: [
      { key: 'chat:create', label: 'Create Chat Sessions' },
      { key: 'chat:read', label: 'Read Chat Sessions' },
      { key: 'chat:update', label: 'Update Chat Sessions' },
      { key: 'chat:delete', label: 'Delete Chat Sessions' }
    ]
  }
]
</script>

<template>
  <div class="space-y-6">
    <!-- Section Header -->
    <div class="flex items-center gap-3">
      <div class="flex items-center justify-center size-10 rounded-xl bg-amber-100 dark:bg-amber-900/30 shrink-0">
        <UIcon
          name="i-lucide-lock"
          class="size-5 text-amber-600 dark:text-amber-400"
        />
      </div>
      <div>
        <h2 class="text-lg font-bold">
          Authentication
        </h2>
        <p class="text-sm text-muted">
          Secure your API requests with scoped API keys
        </p>
      </div>
    </div>

    <!-- Auth Info Card -->
    <div class="rounded-xl border border-default bg-default overflow-hidden">
      <div class="px-5 py-4 border-b border-default bg-muted/20">
        <div class="flex items-center gap-2">
          <UIcon
            name="i-lucide-info"
            class="size-4 text-primary shrink-0"
          />
          <p class="text-sm">
            All API requests require a Platform API Key passed via the
            <code class=" text-xs bg-primary/10 text-primary px-1.5 py-0.5 rounded-md font-medium">X-API-Key</code>
            header.
          </p>
        </div>
      </div>

      <!-- Code Examples with Tabs -->
      <div class="p-5">
        <div class="flex items-center gap-1 mb-3">
          <button
            v-for="tab in codeTabs"
            :key="tab.value"
            class="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg transition-colors"
            :class="codeTab === tab.value
              ? 'bg-primary/10 text-primary'
              : 'text-muted hover:text-default hover:bg-muted/50'"
            @click="codeTab = tab.value"
          >
            <UIcon
              :name="tab.icon"
              class="size-3.5"
            />
            {{ tab.label }}
          </button>
        </div>
        <DeveloperCodeBlock
          v-if="codeTab === 'curl'"
          :code="curlExample"
          :lang="codeLangs.curl"
        />
        <DeveloperCodeBlock
          v-else-if="codeTab === 'python'"
          :code="pythonExample"
          :lang="codeLangs.python"
        />
        <DeveloperCodeBlock
          v-else
          :code="jsExample"
          :lang="codeLangs.js"
        />
      </div>
    </div>

    <!-- Scopes & Rate Limits Grid -->
    <div class="grid grid-cols-1 lg:grid-cols-5 gap-4">
      <!-- Scopes -->
      <div class="lg:col-span-3 rounded-xl border border-default bg-default overflow-hidden">
        <div class="px-5 py-3.5 border-b border-default">
          <div class="flex items-center gap-2">
            <UIcon
              name="i-lucide-shield-check"
              class="size-4 text-primary"
            />
            <h3 class="text-sm font-semibold">
              Available Scopes
            </h3>
          </div>
        </div>
        <div class="p-4 space-y-3">
          <div
            v-for="group in scopeGroups"
            :key="group.label"
          >
            <p class="text-[11px] font-semibold uppercase tracking-wider text-muted mb-1.5 px-1">
              {{ group.label }}
            </p>
            <div class="flex flex-wrap gap-1.5">
              <div
                v-for="scope in group.scopes"
                :key="scope.key"
                class="flex items-center gap-1.5 rounded-lg border border-default px-2.5 py-1.5 bg-muted/20"
              >
                <code class=" text-[11px] font-medium text-default">{{ scope.key }}</code>
                <span class="text-[11px] text-muted hidden sm:inline">{{ scope.label }}</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Rate Limits -->
      <div class="lg:col-span-2">
        <div class="rounded-xl border border-default bg-default overflow-hidden">
          <div class="px-5 py-3.5 border-b border-default">
            <div class="flex items-center gap-2">
              <UIcon
                name="i-lucide-gauge"
                class="size-4 text-amber-500"
              />
              <h3 class="text-sm font-semibold">
                Rate Limits
              </h3>
            </div>
          </div>
          <div class="divide-y divide-default">
            <div
              v-for="rl in RATE_LIMITS"
              :key="rl.tier"
              class="flex items-center justify-between px-5 py-3"
            >
              <span class="text-sm text-muted">{{ rl.tier }}</span>
              <span class=" text-sm font-semibold">{{ rl.limit }}</span>
            </div>
          </div>
          <div class="px-5 py-3 bg-muted/20 border-t border-default">
            <p class="text-xs text-muted">
              Exceeding limits returns
              <code class=" text-[11px] bg-red-500/10 text-red-500 px-1 py-0.5 rounded">429</code>
            </p>
          </div>
        </div>
      </div>
    </div>

    <!-- Error Responses — full width -->
    <div class="rounded-xl border border-default bg-default overflow-hidden">
      <div class="px-5 py-3.5 border-b border-default">
        <div class="flex items-center gap-2">
          <UIcon
            name="i-lucide-alert-triangle"
            class="size-4 text-red-500"
          />
          <h3 class="text-sm font-semibold">
            Error Responses
          </h3>
        </div>
      </div>
      <div class="divide-y divide-default">
        <div class="flex items-start gap-3 px-5 py-3.5">
          <code class=" text-xs font-bold text-amber-500 bg-amber-500/10 px-2 py-0.5 rounded shrink-0 mt-0.5">401</code>
          <div>
            <p class="text-sm font-medium">
              Missing or invalid key
            </p>
            <p class="text-xs text-muted mt-0.5">
              INVALID_API_KEY
            </p>
          </div>
        </div>
        <div class="flex items-start gap-3 px-5 py-3.5">
          <code class=" text-xs font-bold text-orange-500 bg-orange-500/10 px-2 py-0.5 rounded shrink-0 mt-0.5">403</code>
          <div>
            <p class="text-sm font-medium">
              Insufficient scope
            </p>
            <p class="text-xs text-muted mt-0.5">
              INSUFFICIENT_SCOPE
            </p>
          </div>
        </div>
        <div class="flex items-start gap-3 px-5 py-3.5">
          <code class=" text-xs font-bold text-red-500 bg-red-500/10 px-2 py-0.5 rounded shrink-0 mt-0.5">429</code>
          <div>
            <p class="text-sm font-medium">
              Rate limited
            </p>
            <p class="text-xs text-muted mt-0.5">
              RATE_LIMITED
            </p>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
