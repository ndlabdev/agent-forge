<script setup lang="ts">
import type { FormErrorEvent, FormSubmitEvent } from '@nuxt/ui'
import { useCreatePromptMutation } from '~/queries/usePromptTemplates'
import { promptCreateSchema, type PromptCreateForm } from '~/validations/prompt'
import type { PromptVariable } from '~/types/prompt'
import { getErrorMessage } from '~/utils/error'
import { PROMPT_CATEGORIES } from '~/utils/promptLibrary'

definePageMeta({ middleware: 'auth' })

const toast = useToast()
const router = useRouter()
const create = useCreatePromptMutation()
// Yours by default; its owner and admins may make it the organization's (backend core/org_scope).
const { org, isManager: isOrgManager } = useOrgRole()
const shareWithOrg = ref(false)

const form = reactive<PromptCreateForm>({
  name: '',
  description: '',
  content: '',
  category: 'other',
  icon: 'i-lucide-file-text',
  tags: [],
  variables: [] as PromptVariable[],
  changelog: 'First version'
})
const categoryItems = PROMPT_CATEGORIES.map(c => ({ label: c.label, value: c.value, icon: c.icon }))

function addDetected(names: string[]) {
  for (const n of names) {
    if (!form.variables.some(v => v.name === n)) form.variables.push({ name: n, required: false, default: null, description: null })
  }
}

// Leaving with something written asks first.
const saved = ref(false)
const dirty = computed(() => !saved.value && !!(form.name || form.content))
onBeforeRouteLeave(() => !dirty.value || window.confirm('Leave without saving this prompt?'))

async function onSubmit(event: FormSubmitEvent<PromptCreateForm>) {
  try {
    const res = await create.mutateAsync({
      name: event.data.name.trim(),
      description: event.data.description.trim() || null,
      content: event.data.content,
      variables: event.data.variables,
      category: event.data.category,
      icon: event.data.icon,
      tags: event.data.tags,
      changelog: event.data.changelog || null,
      share_with_org: shareWithOrg.value
    })
    saved.value = true
    toast.add({ title: 'Prompt created', color: 'success' })
    router.push(`/prompt-library/${res.data.id}`)
  } catch (err) {
    toast.add({ title: 'Couldn\'t create it', description: getErrorMessage(err, ''), color: 'error' })
  }
}

function focusFirstError(event: FormErrorEvent) {
  const id = event?.errors?.[0]?.id
  if (id) {
    const el = document.getElementById(id)
    el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    el?.focus()
  }
}
</script>

<template>
  <UDashboardPanel id="prompt-new">
    <template #header>
      <UDashboardNavbar>
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #title>
          <div class="flex items-center gap-2.5">
            <UButton
              to="/prompt-library"
              icon="i-lucide-arrow-left"
              color="neutral"
              variant="ghost"
              size="xs"
              aria-label="Back to the Prompt Library"
            />
            <span class="text-sm font-semibold">New prompt</span>
          </div>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <UForm
        :schema="promptCreateSchema"
        :state="form"
        :validate-on="['blur', 'change']"
        class="primary-aa max-w-4xl mx-auto space-y-6"
        @submit="onSubmit"
        @error="focusFirstError"
      >
        <section class="rounded-2xl border border-default bg-default p-5 sm:p-6 space-y-5">
          <h2 class="text-base font-semibold">
            Instructions
          </h2>
          <PromptEditor
            v-model="form.content"
            :variables="form.variables"
            @auto-detect="addDetected"
          />
          <PromptVariableEditor v-model="form.variables" />
        </section>

        <section class="rounded-2xl border border-default bg-default p-5 sm:p-6 space-y-5">
          <h2 class="text-base font-semibold">
            About it
          </h2>
          <UFormField
            label="Name"
            name="name"
            required
          >
            <UInput
              v-model="form.name"
              placeholder="Brand voice"
              class="w-full"
            />
          </UFormField>
          <UFormField
            label="Description"
            name="description"
            hint="Optional"
          >
            <UTextarea
              v-model="form.description"
              placeholder="What it makes an agent do, and when to use it"
              :rows="2"
              class="w-full"
            />
          </UFormField>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <UFormField
              label="Category"
              name="category"
            >
              <USelect
                v-model="form.category"
                :items="categoryItems"
                class="w-full"
              />
            </UFormField>
            <UFormField
              label="Tags"
              name="tags"
              hint="Optional"
              :error-pattern="/^tags\..+/"
            >
              <UInputTags
                v-model="form.tags"
                placeholder="Press Enter to add"
                class="w-full"
              />
            </UFormField>
          </div>
          <UFormField
            label="Icon"
            name="icon"
          >
            <PromptIconPicker v-model="form.icon" />
          </UFormField>
          <UFormField
            v-if="isOrgManager && org"
            label="Whose"
            :description="shareWithOrg
              ? `${org.name}'s: everyone in it can use it; only its owner and admins change it.`
              : 'Yours: only you see and change it.'"
          >
            <div class="flex items-center gap-3">
              <USwitch
                v-model="shareWithOrg"
                :aria-label="`Make it ${org.name}'s`"
              />
              <span class="text-sm">{{ shareWithOrg ? org.name : 'Yours' }}</span>
            </div>
          </UFormField>
        </section>

        <div class="flex justify-end gap-2">
          <UButton
            to="/prompt-library"
            label="Cancel"
            variant="ghost"
            color="neutral"
          />
          <UButton
            type="submit"
            label="Create prompt"
            icon="i-lucide-save"
            :loading="create.isPending.value"
          />
        </div>
      </UForm>
    </template>
  </UDashboardPanel>
</template>
