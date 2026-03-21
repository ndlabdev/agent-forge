<script setup lang="ts">
import type { ABTestFormType } from '~/validations/ab-test'
import { abTestCreateSchema } from '~/validations/ab-test'
import { useCreateABTestMutation, useUploadTaskFilesMutation } from '~/queries/useABTests'

interface Props {
  agentId: string
}

const props = defineProps<Props>()

const open = defineModel<boolean>('open', { required: true })

const toast = useToast()
const createTest = useCreateABTestMutation(toRef(props, 'agentId'))
const uploadFiles = useUploadTaskFilesMutation(toRef(props, 'agentId'))

const { modelFilterOptions } = useAIModelMaps()

let variantKeySeq = 0
function makeVariant(name: string) {
  return { _key: ++variantKeySeq, name, system_prompt: '', model: '' }
}

const state = reactive<ABTestFormType>({
  name: '',
  description: '',
  variants: [
    makeVariant('Variant A'),
    makeVariant('Variant B')
  ],
  tasks: ['']
})

// Stable task keys for v-for — never reuse index as key on mutable lists
let taskKeySeq = 0
const taskKeys = ref<number[]>([++taskKeySeq])

// Derived state for template
const variantCount = computed(() => state.variants.length)
const nonEmptyTaskCount = computed(() => state.tasks.filter(t => t.trim()).length)
const totalRunCount = computed(() => variantCount.value * nonEmptyTaskCount.value)

// Per-task file storage — reactive array parallel to tasks
const taskFiles = ref<File[][]>([[]])

function addVariant() {
  if (state.variants.length >= AB_TEST_MAX_VARIANTS) return
  const letter = String.fromCharCode(65 + state.variants.length)
  state.variants.push(makeVariant(`Variant ${letter}`))
}

function removeVariant(index: number) {
  if (state.variants.length <= AB_TEST_MIN_VARIANTS) return
  state.variants.splice(index, 1)
}

function addTask() {
  if (state.tasks.length >= AB_TEST_MAX_TASKS) return
  state.tasks.push('')
  taskFiles.value.push([])
  taskKeys.value.push(++taskKeySeq)
}

function removeTask(index: number) {
  if (state.tasks.length <= 1) return
  state.tasks.splice(index, 1)
  taskFiles.value.splice(index, 1)
  taskKeys.value.splice(index, 1)
}

async function onSubmit() {
  try {
    const payload = {
      name: state.name,
      description: state.description || undefined,
      variants: state.variants.map(v => ({
        name: v.name,
        system_prompt: v.system_prompt || undefined,
        model: v.model || undefined
      })),
      tasks: state.tasks.filter(t => t.trim())
    }

    const result = await createTest.mutateAsync(payload)
    const testId = result.data.id

    for (let i = 0; i < taskFiles.value.length; i++) {
      const files = taskFiles.value[i]
      if (!files || files.length === 0) continue
      try {
        await uploadFiles.mutateAsync({ testId, taskIndex: i, files })
      } catch (err: unknown) {
        toast.add({
          title: 'File upload warning',
          description: `Task ${i + 1}: ${getErrorMessage(err, 'Failed to upload files')}`,
          color: 'warning'
        })
      }
    }

    toast.add({ title: 'A/B test created', color: 'success' })
    open.value = false
    resetForm()
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to create test.'), color: 'error' })
  }
}

function resetForm() {
  state.name = ''
  state.description = ''
  state.variants = [
    makeVariant('Variant A'),
    makeVariant('Variant B')
  ]
  state.tasks = ['']
  taskFiles.value = [[]]
  taskKeys.value = [++taskKeySeq]
}
</script>

<template>
  <UModal
    v-model:open="open"
    :ui="{ content: 'sm:max-w-2xl' }"
  >
    <template #header>
      <div class="flex items-center gap-3">
        <div class="flex items-center justify-center size-9 rounded-lg bg-primary/10">
          <UIcon
            name="i-lucide-split"
            class="size-4.5 text-primary"
          />
        </div>
        <div>
          <h3 class="text-base font-semibold">
            Create A/B Test
          </h3>
          <p class="text-xs text-muted">
            Compare prompts and models side-by-side
          </p>
        </div>
      </div>
    </template>

    <template #body>
      <UForm
        :schema="abTestCreateSchema"
        :state="state"
        class="space-y-6"
        @submit="onSubmit"
      >
        <!-- Basic info -->
        <div class="space-y-4">
          <UFormField
            label="Test Name"
            name="name"
          >
            <UInput
              v-model="state.name"
              placeholder="e.g., Concise vs Detailed Prompt"
              class="w-full"
            />
          </UFormField>

          <UFormField
            label="Description"
            name="description"
          >
            <UTextarea
              v-model="state.description"
              placeholder="What are you testing? (optional)"
              :rows="2"
              class="w-full"
            />
          </UFormField>
        </div>

        <!-- Variants -->
        <AgentAbTestVariantEditor
          v-model:variants="state.variants"
          :model-options="modelFilterOptions"
          @add="addVariant"
          @remove="removeVariant"
        />

        <!-- Tasks -->
        <AgentAbTestTaskEditor
          v-model:tasks="state.tasks"
          v-model:task-files="taskFiles"
          :task-keys="taskKeys"
          @add="addTask"
          @remove="removeTask"
        />

        <!-- Footer -->
        <div class="flex items-center justify-between pt-2 border-t border-default">
          <p class="text-xs text-muted">
            {{ variantCount }} variants &times; {{ nonEmptyTaskCount }} tasks = {{ totalRunCount }} runs
          </p>
          <div class="flex gap-2">
            <UButton
              color="neutral"
              variant="outline"
              @click="open = false"
            >
              Cancel
            </UButton>
            <UButton
              type="submit"
              :loading="createTest.isPending.value"
            >
              Create Test
            </UButton>
          </div>
        </div>
      </UForm>
    </template>
  </UModal>
</template>
