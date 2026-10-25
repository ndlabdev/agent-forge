<script setup lang="ts">
import type { GallerySettingsView } from '~/types/gallery'
import {
  useApplyGalleryUpdateMutation, useDismissGalleryUpdateMutation, useGalleryUpdateDiffQuery, useGalleryUpdatesQuery
} from '~/queries/useGallery'

// A newer version of the Gallery listing this agent came from
// (docs/MARKETPLACE_PLAN.md MK3): never applied by itself — the owner reads
// what changes, then updates (the current settings are kept in History), skips
// this version, or installs it as a new copy.
const props = defineProps<{ agentId: string }>()

const toast = useToast()
const { data } = useGalleryUpdatesQuery(() => props.agentId)
const update = computed(() => data.value?.data[0] ?? null)

const open = ref(false)
const { data: diffData, isLoading: diffLoading, isError: diffFailed } = useGalleryUpdateDiffQuery(
  () => update.value?.install_id ?? '', open)
const diff = computed(() => diffData.value?.data)

const apply = useApplyGalleryUpdateMutation()
const dismiss = useDismissGalleryUpdateMutation()

const LABELS: Record<keyof GallerySettingsView, string> = {
  system_prompt: 'Instructions',
  model_preference: 'Model',
  tools: 'Tools',
  max_steps: 'Max steps',
  max_budget: 'Max cost per run',
  output_schema: 'Structured answer',
  steps: 'Steps'
}
const YOURS: Record<string, string> = {
  system_prompt: 'the instructions', model_preference: 'the model', tools: 'the tools',
  max_steps: 'max steps', max_budget: 'the max cost', output_schema: 'the structured answer'
}

const promptDiff = computed(() => diff.value && diff.value.changed.includes('system_prompt')
  ? lineDiff(diff.value.before.system_prompt, diff.value.after.system_prompt)
  : [])
const toolsAdded = computed(() => diff.value ? diff.value.after.tools.filter(t => !diff.value!.before.tools.includes(t)) : [])
const toolsRemoved = computed(() => diff.value ? diff.value.before.tools.filter(t => !diff.value!.after.tools.includes(t)) : [])
const otherChanges = computed(() => (diff.value?.changed ?? [])
  .filter(f => !['system_prompt', 'tools', 'output_schema', 'steps'].includes(f))
  .map(f => ({ label: LABELS[f], before: String(diff.value!.before[f]), after: String(diff.value!.after[f]) })))

async function onUpdate() {
  if (!update.value) return
  try {
    const res = await apply.mutateAsync(update.value.install_id)
    open.value = false
    toast.add({
      title: `Updated to version ${update.value?.to_version ?? ''}`.trim(),
      description: res.meta.saved_version
        ? `Your previous settings are kept as version ${res.meta.saved_version} — restore them from History.`
        : 'Nothing it runs with had to change.',
      color: 'success',
      duration: 9000
    })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn’t update', description: getErrorMessage(err, 'Please try again.'), color: 'error' })
  }
}

async function onSkip() {
  if (!update.value) return
  try {
    await dismiss.mutateAsync(update.value.install_id)
    open.value = false
    toast.add({ title: 'Skipped this version', description: 'You’ll hear about the next one.', color: 'neutral' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn’t skip it', description: getErrorMessage(err, 'Please try again.'), color: 'error' })
  }
}
</script>

<template>
  <div
    v-if="update"
    class="primary-aa"
  >
    <!-- One line beside its action: the page's content stays near the top. -->
    <UAlert
      color="info"
      variant="subtle"
      icon="i-lucide-arrow-up-circle"
      orientation="horizontal"
      :title="`Version ${update.to_version} of ${update.listing.name} is in the Gallery — this agent has ${update.from_version}. Nothing changes until you choose.`"
      :actions="[{ label: 'See what changes', color: 'info', variant: 'solid', onClick: () => { open = true } }]"
    />

    <UModal
      v-model:open="open"
      :title="`${update.listing.name}: version ${update.from_version} → ${update.to_version}`"
      :ui="{ content: 'primary-aa sm:max-w-2xl' }"
    >
      <template #body>
        <div
          v-if="diffLoading"
          class="space-y-2"
        >
          <USkeleton
            v-for="i in 3"
            :key="i"
            class="h-10 rounded-lg"
          />
        </div>
        <UAlert
          v-else-if="diffFailed || !diff"
          color="error"
          variant="subtle"
          title="Couldn’t load the changes"
        />
        <div
          v-else
          class="space-y-5"
        >
          <section v-if="diff.changelog.some(c => c.changelog)">
            <h3 class="text-sm font-medium text-highlighted">
              What’s new
            </h3>
            <ul class="mt-1 space-y-1 text-sm text-toned">
              <li
                v-for="c in diff.changelog.filter(c => c.changelog)"
                :key="c.version"
              >
                <span class="font-medium text-default">Version {{ c.version }}:</span> {{ c.changelog }}
              </li>
            </ul>
          </section>

          <UAlert
            v-if="diff.in_place && diff.your_changes.length"
            color="warning"
            variant="subtle"
            icon="i-lucide-triangle-alert"
            title="You changed this agent since you installed it"
            :description="`Updating replaces your changes to ${diff.your_changes.map(f => YOURS[f] ?? f).join(', ')}. They’re kept in History, so you can restore them.`"
          />

          <section v-if="promptDiff.length">
            <h3 class="text-sm font-medium text-highlighted">
              Instructions
            </h3>
            <div
              class="mt-1 max-h-72 overflow-auto rounded-lg border border-default font-mono text-xs"
              tabindex="0"
              role="region"
              aria-label="Changes to the instructions"
            >
              <div
                v-for="(line, i) in promptDiff"
                :key="i"
                class="whitespace-pre-wrap px-3 py-0.5"
                :class="line.kind === 'added' ? 'bg-success/10 text-success' : line.kind === 'removed' ? 'bg-error/10 text-error line-through' : 'text-toned'"
              >
                <span aria-hidden="true">{{ line.kind === 'added' ? '+ ' : line.kind === 'removed' ? '− ' : '  ' }}</span><span
                  class="sr-only"
                >{{ line.kind === 'added' ? 'Added: ' : line.kind === 'removed' ? 'Removed: ' : '' }}</span>{{ line.kind === 'fold' ? '…' : line.text }}
              </div>
            </div>
          </section>

          <section v-if="toolsAdded.length || toolsRemoved.length">
            <h3 class="text-sm font-medium text-highlighted">
              Tools
            </h3>
            <p class="mt-1 text-sm text-toned">
              <template v-if="toolsAdded.length">
                Adds {{ toolsAdded.map(toolLabel).join(', ') }}.
              </template>
              <template v-if="toolsRemoved.length">
                Removes {{ toolsRemoved.map(toolLabel).join(', ') }}.
              </template>
              It keeps asking before what it asks before now, and asks before any new tool that acts outside.
            </p>
          </section>

          <section v-if="otherChanges.length || diff.changed.includes('output_schema') || diff.changed.includes('steps')">
            <h3 class="text-sm font-medium text-highlighted">
              Settings
            </h3>
            <ul class="mt-1 space-y-0.5 text-sm text-toned">
              <li
                v-for="c in otherChanges"
                :key="c.label"
              >
                {{ c.label }}: {{ c.before }} → <span class="text-default">{{ c.after }}</span>
              </li>
              <li v-if="diff.changed.includes('output_schema')">
                The structured answer it returns changes.
              </li>
              <li v-if="diff.changed.includes('steps')">
                Its steps change.
              </li>
            </ul>
          </section>

          <p
            v-if="diff.tests.changed"
            class="text-sm text-toned"
          >
            Its tests change too ({{ diff.tests.before }} → {{ diff.tests.after }})<template v-if="diff.in_place">
              — the Gallery tests in its Evals tab are updated with it
            </template>.
          </p>

          <p
            v-if="!diff.changed.length && !diff.tests.changed"
            class="text-sm text-toned"
          >
            Nothing it runs with changes — only its page in the Gallery.
          </p>

          <p
            v-if="!diff.in_place"
            class="text-sm text-toned"
          >
            An agent with steps updates as a new copy: install version {{ diff.to_version }} from the Gallery,
            and this one stays as it is.
          </p>
        </div>
      </template>

      <template #footer>
        <div class="flex w-full flex-wrap justify-end gap-2">
          <UButton
            color="neutral"
            variant="ghost"
            :loading="dismiss.isPending.value"
            @click="onSkip"
          >
            Skip this version
          </UButton>
          <UButton
            v-if="update.in_place"
            icon="i-lucide-arrow-up-circle"
            :loading="apply.isPending.value"
            :disabled="!diff"
            @click="onUpdate"
          >
            Update
          </UButton>
          <UButton
            v-else
            :to="`/gallery/${update.listing.slug}`"
            icon="i-lucide-download"
          >
            Install the new version
          </UButton>
        </div>
      </template>
    </UModal>
  </div>
</template>
