<script setup lang="ts">
import type { ABTestOut } from '~/types/ab-test'

interface Props {
  tests: ABTestOut[]
  loading: boolean
  startPending: boolean
  cancelPending: boolean
  deletePending: boolean
}

defineProps<Props>()

const emit = defineEmits<{
  create: []
  start: [testId: string]
  cancel: [testId: string]
  delete: [testId: string]
  view: [testId: string]
}>()
</script>

<template>
  <div>
    <div class="flex items-center justify-between mb-4">
      <div class="flex items-center gap-2">
        <h3 class="text-sm font-semibold">
          A/B Tests
        </h3>
        <UBadge
          v-if="tests.length > 0"
          color="neutral"
          variant="subtle"
          size="xs"
        >
          {{ tests.length }}
        </UBadge>
      </div>
      <UButton
        icon="i-lucide-plus"
        size="sm"
        @click="emit('create')"
      >
        New Test
      </UButton>
    </div>

    <!-- Loading -->
    <div
      v-if="loading"
      class="space-y-3"
    >
      <USkeleton
        v-for="i in 2"
        :key="i"
        class="h-24 rounded-xl"
      />
    </div>

    <!-- Empty state -->
    <div
      v-else-if="tests.length === 0"
      class="rounded-xl border border-default bg-elevated/30 py-12 flex flex-col items-center justify-center gap-3"
    >
      <div class="flex items-center justify-center size-12 rounded-xl bg-elevated">
        <UIcon
          name="i-lucide-split"
          class="size-6 text-muted"
        />
      </div>
      <div class="text-center">
        <p class="text-sm font-medium">
          No A/B tests yet
        </p>
        <p class="text-xs text-muted mt-0.5">
          Create a test to compare different prompts and models side-by-side.
        </p>
      </div>
      <UButton
        icon="i-lucide-plus"
        size="sm"
        variant="soft"
        class="mt-1"
        @click="emit('create')"
      >
        Create First Test
      </UButton>
    </div>

    <!-- Test list -->
    <div
      v-else
      class="space-y-3"
    >
      <AgentAbTestCard
        v-for="test in tests"
        :key="test.id"
        :test="test"
        :start-pending="startPending"
        :cancel-pending="cancelPending"
        :delete-pending="deletePending"
        @start="emit('start', test.id)"
        @cancel="emit('cancel', test.id)"
        @delete="emit('delete', test.id)"
        @view="emit('view', test.id)"
      />
    </div>
  </div>
</template>
