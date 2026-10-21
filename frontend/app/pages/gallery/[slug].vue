<script setup lang="ts">
import type { ReportReason } from '~/types/gallery'
import { useGalleryCheckQuery, useGalleryListingQuery, useReportListingMutation } from '~/queries/useGallery'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const slug = computed(() => String(route.params.slug))
const { data, isLoading, isError } = useGalleryListingQuery(slug)
const listing = computed(() => data.value?.data)
useSeoMeta({ title: () => listing.value?.name ?? 'Gallery' })

const isPrompt = computed(() => listing.value?.kind === 'prompt')
const { data: checkData } = useGalleryCheckQuery(slug, false, () => !!listing.value && !isPrompt.value)
const toolState = computed(() => Object.fromEntries((checkData.value?.data.tools ?? []).map(t => [t.name, t.status])))
const installs = computed(() => (checkData.value?.data.installs ?? []).filter(i => i.agent_id))

const installing = ref(false)

// Reporting a community listing (MK4).
const REPORT_REASONS: { label: string, value: ReportReason }[] = [
  { label: 'It tries to take data or credentials', value: 'steals_data' },
  { label: 'It’s harmful or dangerous', value: 'harmful' },
  { label: 'It doesn’t do what it says', value: 'misleading' },
  { label: 'It shows someone’s personal information', value: 'privacy' },
  { label: 'Spam', value: 'spam' },
  { label: 'Something else', value: 'other' }
]
const toast = useToast()
const reporting = ref(false)
const reportReason = ref<ReportReason>('steals_data')
const reportDetail = ref('')
const report = useReportListingMutation(slug)
async function onReport() {
  try {
    await report.mutateAsync({ reason: reportReason.value, detail: reportDetail.value.trim() || undefined })
    reporting.value = false
    toast.add({ title: 'Thanks — we’ll look at it', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn’t send it', description: getErrorMessage(err, ''), color: 'error' })
  }
}

const exampleJson = computed(() => isJsonOutput(listing.value?.example?.output ?? ''))
const exampleOutput = computed(() => demoteHeadings(listing.value?.example?.output ?? ''))
const showPrompt = ref(false)

function formatDate(value: string) {
  return new Date(value).toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' })
}
</script>

<template>
  <UDashboardPanel id="gallery-listing">
    <template #header>
      <UDashboardNavbar :title="listing?.name ?? 'Gallery'">
        <template #leading>
          <UDashboardSidebarCollapse />
          <UButton
            to="/gallery"
            icon="i-lucide-arrow-left"
            color="neutral"
            variant="ghost"
            size="sm"
            aria-label="Back to the Gallery"
          />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div
        v-if="isLoading"
        class="mx-auto w-full max-w-5xl space-y-4"
      >
        <USkeleton class="h-24 rounded-2xl" />
        <USkeleton class="h-64 rounded-2xl" />
      </div>

      <div
        v-else-if="isError || !listing"
        class="flex flex-col items-center py-20 text-center"
      >
        <UIcon
          name="i-lucide-search-x"
          class="mb-3 size-8 text-toned"
        />
        <p class="text-sm font-medium text-highlighted">
          This isn’t in the Gallery
        </p>
        <UButton
          to="/gallery"
          class="mt-4"
          variant="soft"
          color="neutral"
        >
          Back to the Gallery
        </UButton>
      </div>

      <div
        v-else
        class="primary-aa mx-auto w-full max-w-5xl space-y-6"
      >
        <!-- Header -->
        <header class="flex flex-col gap-4 sm:flex-row sm:items-start">
          <div class="flex size-14 shrink-0 items-center justify-center rounded-2xl bg-primary/10 text-primary">
            <UIcon
              :name="listing.icon"
              class="size-7"
            />
          </div>
          <div class="min-w-0 flex-1">
            <h1 class="text-2xl font-semibold text-highlighted">
              {{ listing.name }}
            </h1>
            <div class="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-toned">
              <span
                v-if="listing.official"
                class="inline-flex items-center gap-1 font-medium text-primary"
              >
                <UIcon
                  name="i-lucide-badge-check"
                  class="size-4"
                />Official
              </span>
              <span v-else>By {{ listing.publisher }} · Community</span>
              <span aria-hidden="true">·</span>
              <span>{{ KIND_LABEL[listing.kind] }}</span>
              <span aria-hidden="true">·</span>
              <ULink
                :to="`/gallery?category=${listing.category}`"
                class="hover:text-primary"
              >{{ CATEGORY_LABEL[listing.category] }}</ULink>
              <span aria-hidden="true">·</span>
              <span>Version {{ listing.version }}</span>
              <template v-if="listing.used_by > 0">
                <span aria-hidden="true">·</span>
                <span>Used by {{ listing.used_by }}</span>
              </template>
            </div>
            <p class="mt-3 max-w-2xl text-base text-default">
              {{ listing.summary }}
            </p>
          </div>
          <div class="flex flex-col gap-2 sm:items-end">
            <UButton
              size="lg"
              icon="i-lucide-download"
              @click="installing = true"
            >
              {{ isPrompt ? 'Add to my prompts' : 'Use this agent' }}
            </UButton>
            <p
              v-if="installs.length"
              class="text-xs text-toned"
            >
              You have it:
              <ULink
                :to="`/agents/${installs[0]!.agent_id}`"
                class="text-primary underline"
              >{{ installs[0]!.name }}</ULink>
            </p>
            <UButton
              v-if="!listing.official"
              color="neutral"
              variant="link"
              size="xs"
              icon="i-lucide-flag"
              label="Report"
              @click="reporting = true"
            />
          </div>
        </header>

        <div class="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <!-- Main -->
          <div class="min-w-0 space-y-6 lg:col-span-2">
            <section
              v-if="listing.description"
              aria-labelledby="what-it-does"
            >
              <h2
                id="what-it-does"
                class="mb-2 text-base font-semibold text-highlighted"
              >
                What it does
              </h2>
              <div class="prose prose-sm max-w-none dark:prose-invert">
                <MDC :value="listing.description" />
              </div>
            </section>

            <section
              v-if="listing.example || !isPrompt"
              aria-labelledby="example"
            >
              <h2
                id="example"
                class="mb-2 text-base font-semibold text-highlighted"
              >
                Example
              </h2>
              <div
                v-if="listing.example"
                class="overflow-hidden rounded-xl border border-default"
              >
                <div class="border-b border-default bg-elevated/50 px-4 py-3">
                  <p class="mb-1 text-xs font-medium uppercase tracking-wide text-toned">
                    Asked
                  </p>
                  <p class="whitespace-pre-wrap text-sm text-highlighted">
                    {{ listing.example.input }}
                  </p>
                </div>
                <div
                  class="example-scroll max-h-[28rem] overflow-y-auto px-4 py-3 focus-visible:outline-2 focus-visible:outline-primary"
                  tabindex="0"
                  role="region"
                  aria-label="Example answer"
                >
                  <p class="mb-1 text-xs font-medium uppercase tracking-wide text-toned">
                    Answer
                  </p>
                  <pre
                    v-if="exampleJson"
                    class="whitespace-pre-wrap text-sm text-default"
                  >{{ listing.example.output.trim() }}</pre>
                  <div
                    v-else
                    class="prose prose-sm max-w-none dark:prose-invert"
                  >
                    <MDC :value="exampleOutput" />
                  </div>
                </div>
                <p class="border-t border-default px-4 py-2 text-xs text-toned">
                  A real run on {{ formatDate(listing.example.date) }} with {{ listing.example.model }}<template v-if="listing.example.note">
                    , {{ listing.example.note }}
                  </template>. Answers vary from run to run.
                </p>
              </div>
              <p
                v-else
                class="text-sm text-toned"
              >
                No recorded run yet.
              </p>
            </section>

            <section
              v-if="listing.agent?.steps"
              aria-labelledby="steps"
            >
              <h2
                id="steps"
                class="mb-2 text-base font-semibold text-highlighted"
              >
                Steps
              </h2>
              <ol class="space-y-3">
                <li
                  v-for="(s, i) in listing.agent.steps"
                  :key="i"
                  class="rounded-xl border border-default p-4"
                >
                  <p class="text-sm font-medium text-highlighted">
                    {{ i + 1 }}. {{ s.name ?? s.agent?.name }}
                    <span
                      v-if="s.agent"
                      class="font-normal text-toned"
                    >— {{ s.agent.name }}</span>
                  </p>
                  <p
                    v-if="s.agent?.system_prompt"
                    class="mt-1 text-sm text-toned"
                  >
                    {{ s.agent.system_prompt }}
                  </p>
                  <div
                    v-if="s.agent?.tools.length"
                    class="mt-2 flex flex-wrap gap-1.5"
                  >
                    <span
                      v-for="t in s.agent.tools"
                      :key="t"
                      class="rounded-md bg-elevated px-1.5 py-0.5 text-xs text-toned"
                    >{{ toolLabel(t) }}</span>
                  </div>
                </li>
              </ol>
            </section>

            <section aria-labelledby="the-prompt">
              <div class="mb-2 flex items-center justify-between">
                <h2
                  id="the-prompt"
                  class="text-base font-semibold text-highlighted"
                >
                  {{ isPrompt ? 'The prompt' : listing.agent?.steps ? 'What each step is told' : 'Its instructions' }}
                </h2>
                <UButton
                  v-if="!listing.agent?.steps"
                  color="neutral"
                  variant="ghost"
                  size="xs"
                  :trailing-icon="showPrompt ? 'i-lucide-chevron-up' : 'i-lucide-chevron-down'"
                  :aria-expanded="showPrompt"
                  aria-controls="prompt-text"
                  @click="showPrompt = !showPrompt"
                >
                  {{ showPrompt ? 'Hide' : 'Show in full' }}
                </UButton>
              </div>
              <p
                v-if="listing.agent?.steps"
                class="text-sm text-toned"
              >
                Each step’s instructions are shown above, in full.
              </p>
              <pre
                v-else
                id="prompt-text"
                tabindex="0"
                aria-label="The full instructions"
                class="overflow-x-auto whitespace-pre-wrap rounded-xl border border-default bg-elevated/50 p-4 text-xs leading-relaxed text-default"
                :class="showPrompt ? '' : 'max-h-40 overflow-hidden [mask-image:linear-gradient(to_bottom,black_60%,transparent)]'"
              >{{ isPrompt ? listing.prompt?.content : listing.agent?.system_prompt }}</pre>
              <p class="mt-2 text-xs text-toned">
                Read it before you install — it’s exactly what your copy starts with.
              </p>
            </section>

            <section
              v-if="listing.evals.length"
              aria-labelledby="tests"
            >
              <h2
                id="tests"
                class="mb-2 text-base font-semibold text-highlighted"
              >
                Tests it comes with
              </h2>
              <p
                v-if="listing.tested"
                class="mb-2 text-sm text-toned"
              >
                Passed {{ listing.tested.passed }} of {{ listing.tested.total }} when we ran them on
                {{ formatDate(listing.tested.date) }} with {{ listing.tested.model }}. Run them again on your copy after you change it.
              </p>
              <ul class="space-y-2">
                <li
                  v-for="(c, i) in listing.evals"
                  :key="i"
                  class="rounded-xl border border-default p-3"
                >
                  <p class="line-clamp-3 whitespace-pre-wrap text-sm text-highlighted">
                    {{ c.input }}
                  </p>
                  <ul class="mt-1.5 space-y-0.5">
                    <li
                      v-for="(check, j) in c.checks"
                      :key="j"
                      class="text-xs text-toned"
                    >
                      ✓ {{ check }}
                    </li>
                  </ul>
                </li>
              </ul>
            </section>

            <GalleryReviews :slug="listing.slug" />
          </div>

          <!-- Sidebar -->
          <aside class="space-y-4">
            <section
              v-if="!isPrompt"
              class="rounded-2xl border border-default p-4"
              aria-labelledby="needs"
            >
              <h2
                id="needs"
                class="mb-3 text-sm font-semibold text-highlighted"
              >
                What it needs
              </h2>
              <ul class="space-y-2 text-sm">
                <li
                  v-for="t in listing.tools"
                  :key="t"
                  class="flex items-center gap-2"
                >
                  <UIcon
                    :name="toolState[t] === 'ok' || !toolState[t] ? 'i-lucide-wrench' : toolState[t] === 'needs_plan' ? 'i-lucide-lock' : 'i-lucide-circle-minus'"
                    :class="toolState[t] && toolState[t] !== 'ok' ? 'text-warning' : 'text-toned'"
                    class="size-4 shrink-0"
                  />
                  <span class="text-highlighted">{{ toolLabel(t) }}</span>
                  <span
                    v-if="toolState[t] === 'needs_plan'"
                    class="text-xs text-toned"
                  >needs Pro</span>
                  <span
                    v-else-if="toolState[t] === 'unavailable'"
                    class="text-xs text-toned"
                  >not available</span>
                </li>
                <li
                  v-if="!listing.tools.length"
                  class="text-toned"
                >
                  No tools.
                </li>
                <li
                  v-for="s in listing.requirements.secrets ?? []"
                  :key="s"
                  class="flex items-center gap-2"
                >
                  <UIcon
                    name="i-lucide-key-round"
                    class="size-4 shrink-0 text-toned"
                  />
                  <span>Secret <code>{{ s }}</code></span>
                </li>
                <li
                  v-if="listing.requirements.knowledge"
                  class="flex items-start gap-2"
                >
                  <UIcon
                    name="i-lucide-database"
                    class="mt-0.5 size-4 shrink-0 text-toned"
                  />
                  <span>{{ listing.requirements.knowledge }}</span>
                </li>
              </ul>
              <p
                v-if="listing.requirements.note"
                class="mt-3 text-xs text-toned"
              >
                {{ listing.requirements.note }}
              </p>
            </section>

            <section
              v-if="!isPrompt"
              class="rounded-2xl border border-default p-4"
              aria-labelledby="safety"
            >
              <h2
                id="safety"
                class="mb-2 flex items-center gap-1.5 text-sm font-semibold text-highlighted"
              >
                <UIcon
                  name="i-lucide-shield-check"
                  class="size-4 text-success"
                />Safety
              </h2>
              <p
                v-if="listing.asks_before.length"
                class="text-sm text-toned"
              >
                Your copy asks you before it uses
                <strong class="text-highlighted">{{ listing.asks_before.map(toolLabel).join(', ') }}</strong>
                — you see exactly what it wants to do, then approve or reject.
              </p>
              <p
                v-else
                class="text-sm text-toned"
              >
                None of its tools act outside Heedpilot — they search, read or make things inside your runs.
              </p>
              <p
                v-if="listing.names_sites?.length"
                class="mt-2 text-sm text-toned"
              >
                Its instructions name these sites:
                <strong class="text-highlighted">{{ listing.names_sites.join(', ') }}</strong> — check you expect them.
              </p>
              <p
                v-if="!listing.official"
                class="mt-2 text-xs text-toned"
              >
                Shared by the community and checked before it went public — read its instructions before you install it.
              </p>
            </section>

            <section
              v-if="listing.agent"
              class="rounded-2xl border border-default p-4 text-sm"
              aria-labelledby="settings"
            >
              <h2
                id="settings"
                class="mb-2 text-sm font-semibold text-highlighted"
              >
                Settings
              </h2>
              <dl class="grid grid-cols-2 gap-y-1.5 text-toned">
                <dt>Model</dt>
                <dd class="text-right text-highlighted">
                  {{ listing.agent.model_preference === 'auto' ? 'Automatic' : listing.agent.model_preference }}
                </dd>
                <template v-if="!listing.agent.steps">
                  <dt>Max steps</dt>
                  <dd class="text-right text-highlighted">
                    {{ listing.agent.max_steps }}
                  </dd>
                  <dt>Max cost per run</dt>
                  <dd class="text-right text-highlighted">
                    ${{ Number(listing.agent.max_budget).toFixed(2) }}
                  </dd>
                </template>
                <template v-if="listing.agent.has_output_schema">
                  <dt>Answer</dt>
                  <dd class="text-right text-highlighted">
                    Structured (JSON)
                  </dd>
                </template>
              </dl>
              <p class="mt-2 text-xs text-toned">
                On the Free plan, runs use the fast models.
              </p>
            </section>

            <section
              v-if="isPrompt && listing.prompt"
              class="rounded-2xl border border-default p-4"
              aria-labelledby="variables"
            >
              <h2
                id="variables"
                class="mb-2 text-sm font-semibold text-highlighted"
              >
                You fill in
              </h2>
              <ul class="space-y-1.5 text-sm">
                <li
                  v-for="v in listing.prompt.variables"
                  :key="v.name"
                >
                  <code class="text-highlighted">{{ v.name }}</code>
                  <span
                    v-if="v.required"
                    class="text-xs text-toned"
                  > · required</span>
                  <span
                    v-if="v.description"
                    class="block text-xs text-toned"
                  >{{ v.description }}</span>
                </li>
              </ul>
            </section>

            <section
              class="rounded-2xl border border-default p-4"
              aria-labelledby="versions"
            >
              <h2
                id="versions"
                class="mb-2 text-sm font-semibold text-highlighted"
              >
                Versions
              </h2>
              <ul class="space-y-2 text-sm">
                <li
                  v-for="v in listing.versions"
                  :key="v.version"
                >
                  <span class="font-medium text-highlighted">{{ v.version }}</span>
                  <span class="text-toned"> · {{ formatDate(v.published_at) }}</span>
                  <span
                    v-if="v.changelog"
                    class="block text-xs text-toned"
                  >{{ v.changelog }}</span>
                </li>
              </ul>
            </section>
          </aside>
        </div>

        <GalleryInstallModal
          v-model:open="installing"
          :listing="listing"
        />

        <UModal
          v-model:open="reporting"
          :title="`Report ${listing.name}`"
          description="We look at every report; three reports hide it until we have."
          :ui="{ content: 'primary-aa' }"
        >
          <template #body>
            <div class="space-y-4">
              <UFormField
                label="What’s wrong"
                name="reason"
              >
                <USelect
                  v-model="reportReason"
                  :items="REPORT_REASONS"
                  class="w-full"
                />
              </UFormField>
              <UFormField
                label="Details (optional)"
                name="detail"
              >
                <UTextarea
                  v-model="reportDetail"
                  :rows="3"
                  :maxlength="1000"
                  class="w-full"
                />
              </UFormField>
            </div>
          </template>
          <template #footer>
            <div class="flex w-full justify-end gap-2">
              <UButton
                color="neutral"
                variant="ghost"
                @click="reporting = false"
              >
                Cancel
              </UButton>
              <UButton
                color="error"
                :loading="report.isPending.value"
                @click="onReport"
              >
                Send report
              </UButton>
            </div>
          </template>
        </UModal>
      </div>
    </template>
  </UDashboardPanel>
</template>
