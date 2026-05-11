<script setup lang="ts">
import { useUserTier } from '~/composables/useUserTier'

const tasks = defineModel<string[]>('tasks', { required: true })
const taskFiles = defineModel<File[][]>('taskFiles', { required: true })

defineProps<{
  taskKeys: number[]
}>()

const { tier: userTier } = useUserTier()

const emit = defineEmits<{
  add: []
  remove: [index: number]
}>()
</script>

<template>
  <div>
    <div class="flex items-center justify-between mb-3">
      <div class="flex items-center gap-2">
        <UIcon
          name="i-lucide-list-checks"
          class="size-4 text-muted"
        />
        <label class="text-sm font-medium">Test Tasks</label>
        <span class="text-xs text-muted tabular-nums">({{ tasks.length }}/{{ AB_TEST_MAX_TASKS }})</span>
      </div>
      <UButton
        v-if="tasks.length < AB_TEST_MAX_TASKS"
        icon="i-lucide-plus"
        size="xs"
        variant="soft"
        @click="emit('add')"
      >
        Add
      </UButton>
    </div>

    <div class="space-y-4">
      <div
        v-for="(_, i) in tasks"
        :key="taskKeys[i]"
        class="space-y-2"
      >
        <div class="flex items-start gap-2">
          <span class="flex items-center justify-center size-6 rounded-md bg-elevated text-[11px] font-medium text-muted mt-1.5 shrink-0 tabular-nums">{{ i + 1 }}</span>
          <UFormField
            :name="`tasks.${i}`"
            class="flex-1"
          >
            <UTextarea
              v-model="tasks[i]"
              placeholder="Describe the task for the agent"
              :rows="2"
              class="w-full"
            />
          </UFormField>
          <UButton
            v-if="tasks.length > 1"
            icon="i-lucide-x"
            size="xs"
            color="neutral"
            variant="ghost"
            class="mt-1.5"
            @click="emit('remove', i)"
          />
        </div>

        <!-- File upload per task -->
        <div class="ml-8">
          <CommonFileDropZone
            v-model:files="taskFiles[i]"
            :tier="userTier"
          />
        </div>
      </div>
    </div>
  </div>
</template>
