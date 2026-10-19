<script setup lang="ts">
import type { FormErrorEvent, FormSubmitEvent } from '@nuxt/ui'
import { usePromptsQuery, useCreatePromptMutation, useDeletePromptMutation, useUnpublishPromptMutation } from '~/queries/usePromptTemplates'
import { promptCreateSchema, type PromptCreateForm } from '~/validations/prompt'
import type { PromptTemplate, PromptVariable } from '~/types/prompt'
import { getErrorMessage } from '~/utils/error'

definePageMeta({ middleware: 'auth' })

const toast = useToast()
const router = useRouter()

const filters = ref<{ search?: string, category?: string }>({})

const { data, isLoading } = usePromptsQuery(filters)
const createMutation = useCreatePromptMutation()
// Yours by default; its owner and admins may make it the organization's (backend core/org_scope).
const { org, isManager: isOrgManager } = useOrgRole()
const shareWithOrg = ref(false)
const deleteMutation = useDeletePromptMutation()
const unpublishMutation = useUnpublishPromptMutation()

const templates = computed<PromptTemplate[]>(() => data.value?.data ?? [])
const total = computed(() => templates.value.length)
const hasFilters = computed(() => !!(filters.value.search || filters.value.category))

// ── Inline create form ──────────────────────────────────────
const showForm = ref(false)
const form = reactive<PromptCreateForm>({
  name: '',
  description: '',
  content: '',
  category: 'general',
  icon: 'i-lucide-file-text',
  tags: [],
  variables: [] as PromptVariable[],
  changelog: 'Initial version'
})

function resetForm() {
  form.name = ''
  form.description = ''
  form.content = ''
  form.category = 'general'
  form.icon = 'i-lucide-file-text'
  form.tags = []
  form.variables = []
  form.changelog = 'Initial version'
  shareWithOrg.value = false
}

async function onSubmit(event: FormSubmitEvent<PromptCreateForm>) {
  try {
    const res = await createMutation.mutateAsync({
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
    toast.add({ title: 'Prompt created', color: 'success' })
    resetForm()
    showForm.value = false
    router.push(`/prompt-library/${res.data.id}`)
  } catch (err: unknown) {
    toast.add({
      title: 'Failed to create',
      description: getErrorMessage(err, 'Could not create prompt.'),
      color: 'error'
    })
  }
}

function onError(event: FormErrorEvent) {
  // UX: scroll/focus the first invalid field so user knows where to look
  const id = event?.errors?.[0]?.id
  if (id) {
    const el = document.getElementById(id)
    el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    el?.focus()
  }
}

// ── Delete / unpublish ──────────────────────────────────────
const pendingDelete = ref<PromptTemplate | null>(null)
const pendingUnpublish = ref<PromptTemplate | null>(null)

async function confirmDelete() {
  if (!pendingDelete.value) return
  try {
    await deleteMutation.mutateAsync(pendingDelete.value.id)
    toast.add({ title: 'Deleted', color: 'success' })
  } catch (err) {
    toast.add({ title: 'Delete failed', description: getErrorMessage(err, ''), color: 'error' })
  } finally {
    pendingDelete.value = null
  }
}

async function confirmUnpublish() {
  if (!pendingUnpublish.value) return
  try {
    await unpublishMutation.mutateAsync(pendingUnpublish.value.id)
    toast.add({ title: 'Unpublished', color: 'success' })
  } catch (err) {
    toast.add({ title: 'Unpublish failed', description: getErrorMessage(err, ''), color: 'error' })
  } finally {
    pendingUnpublish.value = null
  }
}

const showPublishModal = ref(false)
const publishTarget = ref<PromptTemplate | null>(null)
function openPublish(t: PromptTemplate) {
  publishTarget.value = t
  showPublishModal.value = true
}
</script>

<template>
  <UDashboardPanel id="prompt-library">
    <template #header>
      <UDashboardNavbar title="Prompt Library">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            to="/marketplace/prompts"
            icon="i-lucide-store"
            color="neutral"
            variant="outline"
            size="sm"
          >
            Marketplace
          </UButton>
          <UButton
            v-if="!showForm"
            label="New Prompt"
            icon="i-lucide-plus"
            size="sm"
            @click="showForm = true"
          />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="space-y-5">
        <!-- Loading -->
        <div
          v-if="isLoading"
          class="space-y-4"
        >
          <USkeleton class="h-9 w-full max-w-md rounded-lg" />
          <div class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            <USkeleton
              v-for="i in 3"
              :key="i"
              class="h-44 rounded-xl"
            />
          </div>
        </div>

        <!-- Empty (no prompts, no filters) -->
        <UEmpty
          v-else-if="total === 0 && !hasFilters && !showForm"
          icon="i-lucide-file-text"
          title="No prompts yet"
          description="Create a reusable prompt template with variables and version history, or browse public ones."
          :actions="[
            { label: 'New Prompt', icon: 'i-lucide-plus', onClick: () => { showForm = true } },
            { label: 'Browse Marketplace', to: '/marketplace/prompts', icon: 'i-lucide-store', variant: 'outline' as const, color: 'neutral' as const }
          ]"
        />

        <template v-else>
          <!-- Inline create form -->
          <div
            v-if="showForm"
            class="rounded-xl border border-default bg-default p-5 sm:p-6"
          >
            <div class="flex items-start justify-between gap-4 mb-5">
              <div class="flex items-start gap-3">
                <div class="flex items-center justify-center w-10 h-10 rounded-xl bg-violet-50 dark:bg-violet-950 shrink-0">
                  <UIcon
                    name="i-lucide-file-plus"
                    class="w-5 h-5 text-violet-600 dark:text-violet-400"
                  />
                </div>
                <div>
                  <h2 class="text-base font-semibold leading-tight">
                    New Prompt
                  </h2>
                  <p class="text-xs text-muted mt-0.5">
                    Create a reusable prompt template with optional variables.
                  </p>
                </div>
              </div>
              <UButton
                icon="i-lucide-x"
                variant="ghost"
                color="neutral"
                size="sm"
                aria-label="Cancel"
                @click="() => { showForm = false; resetForm() }"
              />
            </div>

            <UForm
              :schema="promptCreateSchema"
              :state="form"
              :validate-on="['blur', 'change', 'input']"
              :validate-on-input-delay="500"
              class="space-y-5"
              @submit="onSubmit"
              @error="onError"
            >
              <UFormField
                label="Name"
                name="name"
                required
              >
                <UInput
                  v-model="form.name"
                  placeholder="Research Assistant"
                  class="w-full"
                />
              </UFormField>

              <UFormField
                label="Description"
                name="description"
              >
                <UTextarea
                  v-model="form.description"
                  placeholder="What does this prompt do?"
                  :rows="2"
                  class="w-full"
                />
              </UFormField>

              <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <UFormField
                  label="Category"
                  name="category"
                >
                  <UInput
                    v-model="form.category"
                    placeholder="general"
                    class="w-full"
                  />
                </UFormField>
                <UFormField
                  label="Icon"
                  name="icon"
                >
                  <UInput
                    v-model="form.icon"
                    placeholder="i-lucide-file-text"
                    class="w-full font-mono"
                  />
                </UFormField>
              </div>

              <UFormField
                label="Tags"
                name="tags"
                :error-pattern="/^tags\..+/"
              >
                <UInputTags
                  v-model="form.tags"
                  placeholder="Press Enter to add..."
                  class="w-full"
                />
              </UFormField>

              <PromptEditor
                v-model="form.content"
                :variables="form.variables"
                @auto-detect="(names) => {
                  names.forEach(n => {
                    if (!form.variables.some(v => v.name === n)) {
                      form.variables.push({ name: n, required: false, default: null, description: null })
                    }
                  })
                }"
              />

              <PromptVariableEditor v-model="form.variables" />

              <UFormField
                v-if="isOrgManager && org"
                label="Whose"
                :description="shareWithOrg
                  ? `${org.name}'s: everyone in it uses it; only its owner and admins change it.`
                  : 'Yours: only you see and change it.'"
              >
                <div class="flex items-center gap-3">
                  <USwitch v-model="shareWithOrg" />
                  <span class="text-sm">{{ shareWithOrg ? org.name : 'Yours' }}</span>
                </div>
              </UFormField>

              <div class="flex justify-end gap-2 pt-3 border-t border-default">
                <UButton
                  label="Cancel"
                  variant="ghost"
                  color="neutral"
                  @click="() => { showForm = false; resetForm() }"
                />
                <UButton
                  type="submit"
                  label="Create Prompt"
                  icon="i-lucide-save"
                  :loading="createMutation.isPending.value"
                />
              </div>
            </UForm>
          </div>

          <!-- Filters -->
          <PromptFilterBar
            v-if="!showForm"
            v-model="filters"
            :total="total"
          />

          <!-- Grid -->
          <div
            v-if="templates.length > 0"
            class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4"
          >
            <PromptCard
              v-for="t in templates"
              :key="t.id"
              :template="t"
              @edit="router.push(`/prompt-library/${t.id}`)"
              @delete="pendingDelete = t"
              @publish="openPublish(t)"
              @unpublish="pendingUnpublish = t"
            />
          </div>

          <!-- No results for filter -->
          <div
            v-if="templates.length === 0 && hasFilters"
            class="text-center py-12"
          >
            <UIcon
              name="i-lucide-search-x"
              class="w-10 h-10 text-muted mx-auto mb-3"
            />
            <p class="text-sm font-medium">
              No prompts match these filters
            </p>
            <UButton
              variant="outline"
              color="neutral"
              size="sm"
              class="mt-4"
              @click="filters = {}"
            >
              Clear all filters
            </UButton>
          </div>
        </template>
      </div>

      <!-- Publish modal -->
      <PromptPublishModal
        v-if="publishTarget"
        v-model:open="showPublishModal"
        :template-id="publishTarget.id"
        :template-name="publishTarget.name"
        @published="(slug) => { toast.add({ title: `Published as ${slug}`, color: 'success' }) }"
      />

      <!-- Delete confirm -->
      <CommonConfirmModal
        :open="!!pendingDelete"
        :title="`Delete &ldquo;${pendingDelete?.name}&rdquo;?`"
        description="This permanently removes the prompt and all its versions. Agents linked to it will fall back to their inline system prompt."
        confirm-label="Delete"
        confirm-color="error"
        :loading="deleteMutation.isPending.value"
        @close="pendingDelete = null"
        @confirm="confirmDelete"
      />

      <!-- Unpublish confirm -->
      <CommonConfirmModal
        :open="!!pendingUnpublish"
        :title="`Unpublish &ldquo;${pendingUnpublish?.name}&rdquo;?`"
        description="Removes it from the public marketplace. Existing clones keep their copies."
        confirm-label="Unpublish"
        confirm-color="warning"
        :loading="unpublishMutation.isPending.value"
        @close="pendingUnpublish = null"
        @confirm="confirmUnpublish"
      />
    </template>
  </UDashboardPanel>
</template>
