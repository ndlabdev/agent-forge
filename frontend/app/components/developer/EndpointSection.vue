<script setup lang="ts">
import type { EndpointDef } from '~/types/ui'

interface Props {
  label: string
  icon: string
  description: string
  endpoints: EndpointDef[]
}

defineProps<Props>()

const METHOD_COLORS: Record<string, { badge: string, dot: string }> = {
  GET: { badge: 'bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border-emerald-500/20', dot: 'bg-emerald-500' },
  POST: { badge: 'bg-blue-500/10 text-blue-700 dark:text-blue-300 border-blue-500/20', dot: 'bg-blue-500' },
  PUT: { badge: 'bg-amber-500/10 text-amber-700 dark:text-amber-300 border-amber-500/20', dot: 'bg-amber-500' },
  PATCH: { badge: 'bg-amber-500/10 text-amber-700 dark:text-amber-300 border-amber-500/20', dot: 'bg-amber-500' },
  DELETE: { badge: 'bg-red-500/10 text-red-700 dark:text-red-300 border-red-500/20', dot: 'bg-red-500' },
  WebSocket: { badge: 'bg-purple-500/10 text-purple-700 dark:text-purple-300 border-purple-500/20', dot: 'bg-purple-500' }
}

const expandedEndpoints = ref<Set<string>>(new Set())

function toggleEndpoint(key: string) {
  if (expandedEndpoints.value.has(key)) {
    expandedEndpoints.value.delete(key)
  } else {
    expandedEndpoints.value.add(key)
  }
}

function getEndpointKey(ep: EndpointDef): string {
  return `${ep.method}-${ep.path}`
}
</script>

<template>
  <div class="space-y-5">
    <!-- Section Header -->
    <div class="flex items-center gap-3">
      <div class="flex items-center justify-center size-10 rounded-xl bg-muted/60 shrink-0">
        <UIcon
          :name="icon"
          class="size-5 text-muted"
        />
      </div>
      <div class="flex-1 min-w-0">
        <div class="flex items-center gap-2.5">
          <h2 class="text-lg font-bold">
            {{ label }}
          </h2>
          <UBadge
            color="neutral"
            variant="subtle"
            size="xs"
          >
            {{ endpoints.length }} endpoint{{ endpoints.length === 1 ? '' : 's' }}
          </UBadge>
        </div>
        <p class="text-sm text-muted">
          {{ description }}
        </p>
      </div>
    </div>

    <!-- Endpoint List -->
    <div class="rounded-xl border border-default bg-default overflow-hidden divide-y divide-default">
      <div
        v-for="ep in endpoints"
        :key="getEndpointKey(ep)"
      >
        <!-- Endpoint Header (always visible) -->
        <button
          class="group flex items-center gap-3 w-full px-5 py-3.5 text-left transition-colors hover:bg-muted/30"
          @click="toggleEndpoint(getEndpointKey(ep))"
        >
          <span
            class="text-[11px] font-bold px-2.5 py-1 rounded-md border shrink-0 tracking-wide"
            :class="METHOD_COLORS[ep.method]?.badge"
          >
            {{ ep.method }}
          </span>
          <code class=" text-sm font-medium truncate">{{ ep.path }}</code>
          <UBadge
            color="neutral"
            variant="subtle"
            size="xs"
            class="ml-auto shrink-0 hidden sm:inline-flex"
          >
            {{ ep.scope }}
          </UBadge>
          <UIcon
            name="i-lucide-chevron-down"
            class="size-4 text-muted shrink-0 transition-transform duration-200"
            :class="expandedEndpoints.has(getEndpointKey(ep)) ? 'rotate-180' : ''"
          />
        </button>

        <!-- Expanded Content -->
        <Transition
          enter-active-class="transition-all duration-200 ease-out"
          enter-from-class="opacity-0 max-h-0"
          enter-to-class="opacity-100 max-h-[2000px]"
          leave-active-class="transition-all duration-150 ease-in"
          leave-from-class="opacity-100 max-h-[2000px]"
          leave-to-class="opacity-0 max-h-0"
        >
          <div
            v-if="expandedEndpoints.has(getEndpointKey(ep))"
            class="overflow-hidden"
          >
            <div class="px-5 pb-5 pt-1 space-y-4 border-t border-default bg-muted/10">
              <!-- Description -->
              <p class="text-sm text-muted">
                {{ ep.description }}
              </p>

              <!-- Scope badge on mobile -->
              <div class="sm:hidden">
                <UBadge
                  color="neutral"
                  variant="subtle"
                  size="xs"
                >
                  {{ ep.scope }}
                </UBadge>
              </div>

              <!-- Request Body -->
              <div v-if="ep.requestBody">
                <div class="flex items-center gap-2 mb-2">
                  <div class="size-1.5 rounded-full bg-blue-500" />
                  <h4 class="text-xs font-semibold uppercase tracking-wider text-muted">
                    Request Body
                  </h4>
                </div>
                <DeveloperCodeBlock
                  :code="ep.requestBody"
                  lang="json"
                />
              </div>

              <!-- Response -->
              <div>
                <div class="flex items-center gap-2 mb-2">
                  <div class="size-1.5 rounded-full bg-emerald-500" />
                  <h4 class="text-xs font-semibold uppercase tracking-wider text-muted">
                    Response
                  </h4>
                </div>
                <DeveloperCodeBlock
                  :code="ep.responseBody"
                  lang="json"
                />
              </div>
            </div>
          </div>
        </Transition>
      </div>
    </div>
  </div>
</template>
