<script setup lang="ts">
import type { GalleryCategory, PublishBody, PublishPreview, PublishResult } from '~/types/gallery'
import { usePublishMutation, usePublishPreviewMutation } from '~/queries/useGallery'
import { useUserQuery } from '~/queries/useUser'

// Publishing an agent or a prompt to the Gallery (docs/MARKETPLACE_PLAN.md
// MK4): fill in its card, see exactly what becomes public and what the checks
// found, then submit. Its first listings are reviewed by a person.
const props = defineProps<{
  agentId?: string
  promptTemplateId?: string
  defaultName: string
  defaultDescription?: string | null
}>()
const open = defineModel<boolean>('open', { default: false })

const toast = useToast()
const { data: me } = useUserQuery()

type Step = 'card' | 'preview' | 'done'
const step = ref<Step>('card')
const form = reactive({ name: '', summary: '', description: '', category: 'operations' as GalleryCategory, changelog: '' })
const preview = ref<PublishPreview | null>(null)
const result = ref<PublishResult | null>(null)
const previewMut = usePublishPreviewMutation()
const publishMut = usePublishMutation()

watch(open, (isOpen) => {
  if (!isOpen) return
  step.value = 'card'
  preview.value = null
  result.value = null
  form.name = props.defaultName
  form.description = props.defaultDescription ?? ''
})

const body = computed<PublishBody>(() => ({
  ...(props.agentId ? { agent_id: props.agentId } : { prompt_template_id: props.promptTemplateId }),
  name: form.name.trim(),
  summary: form.summary.trim(),
  description: form.description.trim() || undefined,
  category: form.category,
  changelog: form.changelog.trim() || undefined
}))
const cardOk = computed(() => body.value.name.length >= 3 && body.value.summary.length >= 10)

async function onPreview() {
  try {
    preview.value = (await previewMut.mutateAsync(body.value)).data
    step.value = 'preview'
  } catch (err: unknown) {
    toast.add({ title: 'Couldn’t prepare it', description: getErrorMessage(err, 'Please try again.'), color: 'error' })
  }
}

async function onPublish() {
  try {
    result.value = (await publishMut.mutateAsync(body.value)).data
    step.value = 'done'
  } catch (err: unknown) {
    toast.add({ title: 'Couldn’t submit it', description: getErrorMessage(err, 'Please try again.'), color: 'error' })
  }
}

const shownPrompt = computed(() => {
  const s = preview.value?.snapshot as Record<string, unknown> | undefined
  if (!s) return ''
  if (typeof s.content === 'string') return s.content
  if (typeof s.system_prompt === 'string') return s.system_prompt
  const steps = (s.step_agents ?? {}) as Record<string, { name?: string, system_prompt?: string }>
  return Object.values(steps).map(a => `## ${a.name}\n${a.system_prompt ?? ''}`).join('\n\n')
})
const shownTools = computed(() => {
  const s = preview.value?.snapshot as Record<string, unknown> | undefined
  if (!s) return [] as string[]
  const own = (s.tools as string[] | undefined) ?? []
  const steps = Object.values((s.step_agents ?? {}) as Record<string, { tools?: string[] }>).flatMap(a => a.tools ?? [])
  return [...new Set([...own, ...steps])]
})
</script>

<template>
  <UModal
    v-model:open="open"
    :title="step === 'done' ? 'Submitted' : 'Publish to the Gallery'"
    :description="step === 'card' ? 'Step 1 of 2 — its card' : step === 'preview' ? 'Step 2 of 2 — exactly what becomes public' : undefined"
    :ui="{ content: 'primary-aa sm:max-w-2xl' }"
  >
    <template #body>
      <div
        v-if="step === 'card'"
        class="space-y-4"
      >
        <UFormField
          label="Name"
          name="name"
          required
        >
          <UInput
            v-model="form.name"
            :maxlength="200"
            class="w-full"
          />
        </UFormField>
        <UFormField
          label="What it does, in one sentence"
          name="summary"
          required
          description="The result it gives — e.g. “Turns meeting notes into action items with owners and dates.”"
        >
          <UInput
            v-model="form.summary"
            :maxlength="300"
            class="w-full"
          />
        </UFormField>
        <UFormField
          label="Description"
          name="description"
          description="What to give it, what it does, what you get. Markdown works."
        >
          <UTextarea
            v-model="form.description"
            :rows="4"
            :maxlength="5000"
            autoresize
            class="w-full"
          />
        </UFormField>
        <UFormField
          label="Category"
          name="category"
        >
          <USelect
            v-model="form.category"
            :items="GALLERY_CATEGORIES.map(c => ({ label: c.label, value: c.value }))"
            class="w-full sm:w-56"
          />
        </UFormField>
        <UFormField
          label="What’s new (for a new version)"
          name="changelog"
        >
          <UInput
            v-model="form.changelog"
            :maxlength="1000"
            class="w-full"
          />
        </UFormField>
        <p class="text-xs text-toned">
          It shows as by <strong class="text-default">{{ me?.data.shown_as }}</strong> (or your organization’s name, for
          its agents) — change your public name in Settings → Profile.
        </p>
      </div>

      <div
        v-else-if="step === 'preview' && preview"
        class="space-y-4"
      >
        <UAlert
          v-if="preview.blocking.length"
          color="error"
          variant="subtle"
          icon="i-lucide-octagon-x"
          title="Fix this before you can publish"
        >
          <template #description>
            <ul class="list-disc pl-4">
              <li
                v-for="(b, i) in preview.blocking"
                :key="i"
              >
                {{ b }}
              </li>
            </ul>
          </template>
        </UAlert>
        <UAlert
          v-else-if="preview.flags.length"
          color="warning"
          variant="subtle"
          icon="i-lucide-eye"
          title="A person will review it first"
        >
          <template #description>
            <ul class="list-disc pl-4">
              <li
                v-for="(f, i) in preview.flags"
                :key="i"
              >
                It {{ f }}.
              </li>
            </ul>
          </template>
        </UAlert>
        <UAlert
          v-else
          color="success"
          variant="subtle"
          icon="i-lucide-shield-check"
          :title="preview.auto_publish_possible ? 'Nothing found — it can go public once a model has reviewed it' : 'Nothing found'"
          :description="preview.auto_publish_possible ? undefined : 'Your first listings are reviewed by a person before they go public. A model also reviews it when you submit.'"
        />

        <section>
          <h3 class="text-sm font-medium text-highlighted">
            {{ preview.kind === 'prompt' ? 'The prompt' : 'Its instructions' }} — public, word for word
          </h3>
          <pre
            class="mt-1 max-h-56 overflow-auto whitespace-pre-wrap rounded-lg border border-default bg-elevated/50 p-3 text-xs text-default"
            tabindex="0"
            aria-label="What becomes public"
          >{{ shownPrompt }}</pre>
        </section>
        <section v-if="preview.kind !== 'prompt'">
          <h3 class="text-sm font-medium text-highlighted">
            Tools
          </h3>
          <p class="mt-1 text-sm text-toned">
            {{ shownTools.length ? shownTools.map(toolLabel).join(', ') : 'None' }}.
            <template v-if="preview.left_out_tools.length">
              Not included — your own tools: {{ preview.left_out_tools.join(', ') }}; installers connect their own.
            </template>
          </p>
        </section>
        <p
          v-if="preview.names_sites.length"
          class="text-sm text-toned"
        >
          Its page will list the sites it names: {{ preview.names_sites.join(', ') }}.
        </p>
        <p class="text-xs text-toned">
          Never included: its memory, knowledge bases, secrets and run history. Changing the agent later changes nothing
          public until you publish a new version.
        </p>
      </div>

      <div
        v-else-if="step === 'done' && result"
        class="space-y-3 text-sm"
      >
        <p
          v-if="result.review_status === 'published'"
          class="text-highlighted"
        >
          Version {{ result.version }} is public.
          <ULink
            :to="`/gallery/${result.slug}`"
            class="text-primary underline"
          >See it in the Gallery</ULink>.
        </p>
        <template v-else>
          <p class="text-highlighted">
            Version {{ result.version }} is waiting for review — you’ll get a notification when it’s decided.
          </p>
          <ul
            v-if="result.flags.length"
            class="list-disc pl-4 text-toned"
          >
            <li
              v-for="(f, i) in result.flags"
              :key="i"
            >
              It {{ f }}.
            </li>
          </ul>
        </template>
        <ULink
          to="/gallery/mine"
          class="text-primary underline"
        >Your listings</ULink>
      </div>
    </template>

    <template #footer>
      <div class="flex w-full justify-end gap-2">
        <template v-if="step === 'card'">
          <UButton
            color="neutral"
            variant="ghost"
            @click="open = false"
          >
            Cancel
          </UButton>
          <UButton
            :disabled="!cardOk"
            :loading="previewMut.isPending.value"
            trailing-icon="i-lucide-arrow-right"
            @click="onPreview"
          >
            Preview
          </UButton>
        </template>
        <template v-else-if="step === 'preview'">
          <UButton
            color="neutral"
            variant="ghost"
            @click="step = 'card'"
          >
            Back
          </UButton>
          <UButton
            :disabled="!!preview?.blocking.length"
            :loading="publishMut.isPending.value"
            icon="i-lucide-upload"
            @click="onPublish"
          >
            Submit
          </UButton>
        </template>
        <UButton
          v-else
          @click="open = false"
        >
          Done
        </UButton>
      </div>
    </template>
  </UModal>
</template>
