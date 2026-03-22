<script setup lang="ts">
import type { EndpointDef } from '~/types/ui'

interface EndpointSection {
  id: string
  label: string
  icon: string
  description: string
  endpoints: EndpointDef[]
}

interface Props {
  baseUrl: string
  endpointSections: EndpointSection[]
}

defineProps<Props>()

const emit = defineEmits<{
  navigate: [id: string]
}>()

const quickStartSteps = [
  { step: '1', title: 'Create an API Key', description: 'Go to Settings > Developer and generate a scoped key', icon: 'i-lucide-key-round' },
  { step: '2', title: 'Add the Header', description: 'Include X-API-Key in every request', icon: 'i-lucide-code' },
  { step: '3', title: 'Make Requests', description: 'Call any endpoint your key has access to', icon: 'i-lucide-send' }
]
</script>

<template>
  <div class="space-y-6">
    <!-- Hero -->
    <div class="relative overflow-hidden rounded-2xl border border-default bg-gradient-to-br from-primary-50/80 via-default to-default dark:from-primary-950/30 dark:via-default dark:to-default p-6 sm:p-8">
      <div class="absolute top-0 right-0 w-64 h-64 bg-primary/5 rounded-full -translate-y-1/2 translate-x-1/4 blur-3xl" />
      <div class="relative">
        <div class="flex items-start gap-4">
          <div class="flex items-center justify-center size-14 rounded-2xl bg-primary/10 dark:bg-primary/20 shrink-0">
            <UIcon
              name="i-lucide-terminal"
              class="size-7 text-primary"
            />
          </div>
          <div class="flex-1 min-w-0">
            <h1 class="text-xl sm:text-2xl font-bold tracking-tight">
              AgentForge REST API
            </h1>
            <p class="text-sm sm:text-base text-muted mt-1 leading-relaxed">
              Manage agents, trigger runs, and orchestrate workflows programmatically.
            </p>
          </div>
        </div>

        <div class="mt-5 flex items-center gap-3 rounded-xl bg-gray-950 dark:bg-gray-950/80 border border-gray-800/60 px-4 py-3">
          <span class="text-[11px] uppercase tracking-wider font-semibold text-gray-500">Base URL</span>
          <code class="font-mono text-sm text-emerald-400 font-medium truncate">{{ baseUrl }}</code>
          <DeveloperCopyButton
            :text="baseUrl"
            class="ml-auto"
          />
        </div>
      </div>
    </div>

    <!-- Quick Start -->
    <div>
      <h2 class="text-sm font-semibold mb-3">
        Quick Start
      </h2>
      <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div
          v-for="item in quickStartSteps"
          :key="item.step"
          class="group relative rounded-xl border border-default bg-default p-4 transition-colors hover:border-primary/30"
        >
          <div class="flex items-center gap-3 mb-2">
            <div class="flex items-center justify-center size-8 rounded-lg bg-primary/10 text-primary text-xs font-bold">
              {{ item.step }}
            </div>
            <h3 class="text-sm font-semibold">
              {{ item.title }}
            </h3>
          </div>
          <p class="text-xs text-muted leading-relaxed pl-11">
            {{ item.description }}
          </p>
        </div>
      </div>
    </div>

    <!-- API Resources Grid -->
    <div>
      <h2 class="text-sm font-semibold mb-3">
        API Resources
      </h2>
      <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
        <button
          v-for="section in endpointSections"
          :key="section.id"
          class="group flex items-start gap-3.5 rounded-xl border border-default bg-default p-4 text-left transition-all hover:border-primary/30 hover:shadow-sm"
          @click="emit('navigate', section.id)"
        >
          <div class="flex items-center justify-center size-10 rounded-xl bg-muted/60 group-hover:bg-primary/10 transition-colors shrink-0">
            <UIcon
              :name="section.icon"
              class="size-5 text-muted group-hover:text-primary transition-colors"
            />
          </div>
          <div class="flex-1 min-w-0">
            <div class="flex items-center gap-2">
              <h3 class="text-sm font-semibold group-hover:text-primary transition-colors">
                {{ section.label }}
              </h3>
              <UBadge
                color="neutral"
                variant="subtle"
                size="xs"
              >
                {{ section.endpoints.length }}
              </UBadge>
            </div>
            <p class="text-xs text-muted mt-0.5 leading-relaxed">
              {{ section.description }}
            </p>
          </div>
          <UIcon
            name="i-lucide-arrow-right"
            class="size-4 text-muted shrink-0 mt-0.5 opacity-0 -translate-x-1 group-hover:opacity-100 group-hover:translate-x-0 transition-all"
          />
        </button>
      </div>
    </div>
  </div>
</template>
