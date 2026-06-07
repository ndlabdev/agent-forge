<script setup lang="ts">
import type { NavigationMenuItem } from '@nuxt/ui'

const open = ref(false)

const sel = () => {
  open.value = false
}

const mainLinks: NavigationMenuItem[] = [
  { label: 'Overview', icon: 'i-lucide-layout-dashboard', to: '/admin', onSelect: sel },
  { label: 'Users', icon: 'i-lucide-users', to: '/admin/users', onSelect: sel },
  { label: 'Agents', icon: 'i-lucide-bot', to: '/admin/agents', onSelect: sel },
  { label: 'Runs', icon: 'i-lucide-play-circle', to: '/admin/runs', onSelect: sel },
  { label: 'Chat Sessions', icon: 'i-lucide-message-square-text', to: '/admin/chat-sessions', onSelect: sel },
  { label: 'Workflows', icon: 'i-lucide-git-branch', to: '/admin/workflows', onSelect: sel },
  { label: 'Workflow Runs', icon: 'i-lucide-workflow', to: '/admin/workflow-runs', onSelect: sel },
  { label: 'Organizations', icon: 'i-lucide-building-2', to: '/admin/orgs', onSelect: sel },
  { label: 'Knowledge Bases', icon: 'i-lucide-book-open', to: '/admin/knowledge-bases', onSelect: sel },
  { label: 'AI Models', icon: 'i-lucide-brain', to: '/admin/ai-models', onSelect: sel },
  { label: 'Tools', icon: 'i-lucide-wrench', to: '/admin/tools', onSelect: sel },
  { label: 'Custom Tools', icon: 'i-lucide-puzzle', to: '/admin/custom-tools', onSelect: sel },
  { label: 'MCP Servers', icon: 'i-lucide-server', to: '/admin/mcp-servers', onSelect: sel },
  { label: 'Schedules', icon: 'i-lucide-clock', to: '/admin/schedules', onSelect: sel },
  { label: 'Webhooks', icon: 'i-lucide-webhook', to: '/admin/webhooks', onSelect: sel },
  { label: 'A/B Tests', icon: 'i-lucide-flask-conical', to: '/admin/ab-tests', onSelect: sel },
  { label: 'Fine-Tuning', icon: 'i-lucide-sparkles', to: '/admin/fine-tuning', onSelect: sel },
  { label: 'Marketplace', icon: 'i-lucide-store', to: '/admin/marketplace', onSelect: sel },
  { label: 'Alert Rules', icon: 'i-lucide-bell', to: '/admin/alert-rules', onSelect: sel },
  { label: 'Platform Keys', icon: 'i-lucide-key', to: '/admin/platform-keys', onSelect: sel },
  { label: 'Billing', icon: 'i-lucide-credit-card', to: '/admin/billing', onSelect: sel },
  { label: 'Audit Logs', icon: 'i-lucide-shield', to: '/admin/audit-logs', onSelect: sel }
]

const bottomLinks: NavigationMenuItem[] = [{
  label: 'Back to App',
  icon: 'i-lucide-arrow-left',
  to: '/',
  onSelect: () => { open.value = false }
}]
</script>

<template>
  <UDashboardGroup unit="rem">
    <UDashboardSidebar
      id="admin"
      v-model:open="open"
      collapsible
      resizable
      :ui="{
        footer: 'lg:border-t lg:border-default'
      }"
    >
      <template #header="{ collapsed }">
        <NuxtLink
          to="/admin"
          class="w-full"
        >
          <div class="flex items-center gap-2">
            <div class="flex items-center justify-center size-8 rounded-lg bg-amber-100 dark:bg-amber-900/30 shrink-0">
              <UIcon
                name="i-lucide-shield"
                class="size-4 text-amber-600 dark:text-amber-400"
              />
            </div>
            <span
              v-if="!collapsed"
              class="text-sm font-bold truncate"
            >
              Admin Panel
            </span>
          </div>
        </NuxtLink>
      </template>

      <template #default="{ collapsed }">
        <UNavigationMenu
          :collapsed="collapsed"
          :items="mainLinks"
          orientation="vertical"
          tooltip
        />

        <UNavigationMenu
          :collapsed="collapsed"
          :items="bottomLinks"
          orientation="vertical"
          tooltip
          class="mt-auto"
        />
      </template>

      <template #footer="{ collapsed }">
        <div
          class="flex flex-1 items-center gap-1 truncate"
          :class="collapsed ? 'flex-col py-1' : 'px-2 py-1.5'"
        >
          <UColorModeButton
            size="sm"
            variant="ghost"
            color="neutral"
          />
          <UserMenu
            :collapsed="collapsed"
            class="min-w-0"
            :class="collapsed ? '' : 'flex-1'"
          />
        </div>
      </template>
    </UDashboardSidebar>

    <div class="flex flex-col flex-1 min-w-0 overflow-hidden">
      <div class="flex-1 overflow-auto">
        <slot />
      </div>
    </div>
  </UDashboardGroup>
</template>
