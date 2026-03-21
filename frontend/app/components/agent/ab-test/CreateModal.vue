<script setup lang="ts">
import type { ABTestFormType } from '~/validations/ab-test'
import { abTestCreateSchema } from '~/validations/ab-test'
import { useCreateABTestMutation } from '~/queries/useABTests'

interface Props {
  agentId: string
}

const props = defineProps<Props>()

const open = defineModel<boolean>('open', { required: true })

const toast = useToast()
const createTest = useCreateABTestMutation(toRef(props, 'agentId'))

let variantKeySeq = 0
function makeVariant(name: string) {
  return { _key: ++variantKeySeq, name, system_prompt: '', model: '' }
}

const VARIANT_COLORS = ['blue', 'violet', 'amber', 'rose', 'cyan']
function variantColor(i: number) {
  return VARIANT_COLORS[i % VARIANT_COLORS.length] ?? 'blue'
}
const VARIANT_COLOR_MAP: Record<string, { bg: string, text: string, border: string }> = {
  blue: { bg: 'bg-blue-50 dark:bg-blue-950/40', text: 'text-blue-700 dark:text-blue-300', border: 'border-blue-200 dark:border-blue-800' },
  violet: { bg: 'bg-violet-50 dark:bg-violet-950/40', text: 'text-violet-700 dark:text-violet-300', border: 'border-violet-200 dark:border-violet-800' },
  amber: { bg: 'bg-amber-50 dark:bg-amber-950/40', text: 'text-amber-700 dark:text-amber-300', border: 'border-amber-200 dark:border-amber-800' },
  rose: { bg: 'bg-rose-50 dark:bg-rose-950/40', text: 'text-rose-700 dark:text-rose-300', border: 'border-rose-200 dark:border-rose-800' },
  cyan: { bg: 'bg-cyan-50 dark:bg-cyan-950/40', text: 'text-cyan-700 dark:text-cyan-300', border: 'border-cyan-200 dark:border-cyan-800' }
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
}

function removeTask(index: number) {
  if (state.tasks.length <= 1) return
  state.tasks.splice(index, 1)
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

    await createTest.mutateAsync(payload)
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
        <div>
          <div class="flex items-center justify-between mb-3">
            <div class="flex items-center gap-2">
              <UIcon
                name="i-lucide-git-branch"
                class="size-4 text-muted"
              />
              <label class="text-sm font-medium">Variants</label>
              <span class="text-xs text-muted tabular-nums">({{ state.variants.length }}/{{ AB_TEST_MAX_VARIANTS }})</span>
            </div>
            <UButton
              v-if="state.variants.length < AB_TEST_MAX_VARIANTS"
              icon="i-lucide-plus"
              size="xs"
              variant="soft"
              @click="addVariant"
            >
              Add
            </UButton>
          </div>

          <div class="space-y-3">
            <div
              v-for="(variant, i) in state.variants"
              :key="variant._key"
              class="rounded-xl border p-4 space-y-3 transition-colors"
              :class="VARIANT_COLOR_MAP[variantColor(i)]?.border"
            >
              <!-- Variant header -->
              <div class="flex items-center justify-between">
                <div class="flex items-center gap-2">
                  <span
                    class="inline-flex items-center justify-center size-6 rounded-md text-[11px] font-bold"
                    :class="[
                      VARIANT_COLOR_MAP[variantColor(i)]?.bg,
                      VARIANT_COLOR_MAP[variantColor(i)]?.text
                    ]"
                  >{{ String.fromCharCode(65 + i) }}</span>
                  <UFormField
                    :name="`variants.${i}.name`"
                    class="flex-1"
                  >
                    <UInput
                      v-model="variant.name"
                      placeholder="Variant name"
                      size="sm"
                    />
                  </UFormField>
                </div>
                <UButton
                  v-if="state.variants.length > AB_TEST_MIN_VARIANTS"
                  icon="i-lucide-x"
                  size="xs"
                  color="neutral"
                  variant="ghost"
                  class="ml-2"
                  @click="removeVariant(i)"
                />
              </div>

              <UFormField
                :name="`variants.${i}.system_prompt`"
                label="System Prompt Override"
              >
                <UTextarea
                  v-model="variant.system_prompt"
                  placeholder="Leave empty to use agent's default prompt"
                  :rows="3"
                  class="w-full"
                />
              </UFormField>

              <UFormField
                :name="`variants.${i}.model`"
                label="Model Override"
              >
                <UInput
                  v-model="variant.model"
                  placeholder="Leave empty to use agent's default model"
                  size="sm"
                  class="w-full"
                />
              </UFormField>
            </div>
          </div>
        </div>

        <!-- Tasks -->
        <div>
          <div class="flex items-center justify-between mb-3">
            <div class="flex items-center gap-2">
              <UIcon
                name="i-lucide-list-checks"
                class="size-4 text-muted"
              />
              <label class="text-sm font-medium">Test Tasks</label>
              <span class="text-xs text-muted tabular-nums">({{ state.tasks.length }}/{{ AB_TEST_MAX_TASKS }})</span>
            </div>
            <UButton
              v-if="state.tasks.length < AB_TEST_MAX_TASKS"
              icon="i-lucide-plus"
              size="xs"
              variant="soft"
              @click="addTask"
            >
              Add
            </UButton>
          </div>

          <div class="space-y-2">
            <div
              v-for="(_, i) in state.tasks"
              :key="i"
              class="flex items-start gap-2"
            >
              <span class="flex items-center justify-center size-6 rounded-md bg-elevated text-[11px] font-medium text-muted mt-1.5 shrink-0 tabular-nums">{{ i + 1 }}</span>
              <UFormField
                :name="`tasks.${i}`"
                class="flex-1"
              >
                <UTextarea
                  v-model="state.tasks[i]"
                  placeholder="Describe the task for the agent"
                  :rows="2"
                  class="w-full"
                />
              </UFormField>
              <UButton
                v-if="state.tasks.length > 1"
                icon="i-lucide-x"
                size="xs"
                color="neutral"
                variant="ghost"
                class="mt-1.5"
                @click="removeTask(i)"
              />
            </div>
          </div>
        </div>

        <!-- Footer -->
        <div class="flex items-center justify-between pt-2 border-t border-default">
          <p class="text-xs text-muted">
            {{ state.variants.length }} variants &times; {{ state.tasks.filter(t => t.trim()).length || 0 }} tasks = {{ state.variants.length * (state.tasks.filter(t => t.trim()).length || 0) }} runs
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
