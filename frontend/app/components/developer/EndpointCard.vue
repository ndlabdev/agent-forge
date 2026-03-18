<script setup lang="ts">
defineProps<{
  method: string
  path: string
  scope: string
  description: string
  requestBody?: string
  responseBody: string
  methodColors: Record<string, string>
}>()
</script>

<template>
  <div class="rounded-xl border border-default bg-default overflow-hidden">
    <div class="flex items-center gap-3 px-5 py-3.5 border-b border-default">
      <span
        class="text-xs font-bold px-2 py-1 rounded-md shrink-0"
        :class="methodColors[method]"
      >
        {{ method }}
      </span>
      <code class="font-mono text-sm font-medium">{{ path }}</code>
      <UBadge
        color="neutral"
        variant="subtle"
        size="xs"
        class="ml-auto shrink-0"
      >
        {{ scope }}
      </UBadge>
    </div>
    <div class="px-5 py-4 space-y-3">
      <p class="text-sm text-muted">
        {{ description }}
      </p>
      <div v-if="requestBody">
        <h4 class="text-xs font-semibold text-muted mb-1.5">
          Request Body
        </h4>
        <DeveloperCodeBlock
          :code="requestBody"
          lang="json"
        />
      </div>
      <div>
        <h4 class="text-xs font-semibold text-muted mb-1.5">
          Response
        </h4>
        <DeveloperCodeBlock
          :code="responseBody"
          lang="json"
        />
      </div>
    </div>
  </div>
</template>
