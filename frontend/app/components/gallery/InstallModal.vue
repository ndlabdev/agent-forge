<script setup lang="ts">
import type { GalleryListing, InstallMeta } from '~/types/gallery'
import { useGalleryCheckQuery, useInstallListingMutation } from '~/queries/useGallery'
import { useKnowledgeBasesQuery } from '~/queries/useKnowledgeBases'
import { kbCounts } from '~/utils/kb'

const props = defineProps<{ listing: GalleryListing }>()
const open = defineModel<boolean>('open', { default: false })

const toast = useToast()
const { org, role: orgRole } = useOrgRole()
const canMakeOrgAgent = computed(() => !!org.value && orgRole.value !== 'viewer')
const isPrompt = computed(() => props.listing.kind === 'prompt')

type Step = 'check' | 'setup' | 'done'
const step = ref<Step>('check')
const name = ref(props.listing.name)
const orgAgent = ref(false)
const askBefore = ref<string[]>([])
const addTests = ref(true)
const kbIds = ref<string[]>([])

const { data: checkData, isLoading: checking, isError: checkFailed } = useGalleryCheckQuery(
  () => props.listing.slug, orgAgent, () => open.value && !isPrompt.value)
const check = computed(() => checkData.value?.data)
const usableTools = computed(() => (check.value?.tools ?? []).filter(t => t.status === 'ok').map(t => t.name))
const missing = computed(() => (check.value?.tools ?? []).filter(t => t.status !== 'ok'))
const missingSecrets = computed(() => (check.value?.secrets ?? []).filter(s => !s.have))

// The default asks come from the check: every tool that acts outside, and the listing's own.
watch(check, (c) => {
  if (c) askBefore.value = c.asks_before.filter(t => usableTools.value.includes(t))
}, { immediate: true })

const needsKnowledge = computed(() => !isPrompt.value && !!props.listing.requirements.knowledge)
const { data: kbData } = useKnowledgeBasesQuery({ enabled: computed(() => open.value && needsKnowledge.value) })
const kbOptions = computed(() => (kbData.value?.data ?? [])
  .filter(kb => orgAgent.value ? kb.org_id === org.value?.id : !kb.org_id)
  .map(kb => ({ label: `${kb.name} · ${kbCounts(kb)}`, value: kb.id })))
watch(orgAgent, () => {
  kbIds.value = []
})

const install = useInstallListingMutation()
const result = ref<{ id: string, name: string, kind: 'agent' | 'prompt', meta: InstallMeta } | null>(null)
const kbFailed = ref(false)
const { api } = useApi()

async function onInstall() {
  try {
    const res = await install.mutateAsync({
      slug: props.listing.slug,
      body: isPrompt.value
        ? { name: name.value.trim() || undefined }
        : { name: name.value.trim() || undefined, ask_before: askBefore.value, add_tests: addTests.value,
            org_agent: orgAgent.value }
    })
    const data = res.data as { id?: string, prompt_template_id?: string, name: string }
    result.value = { id: (data.id ?? data.prompt_template_id)!, name: data.name, kind: isPrompt.value ? 'prompt' : 'agent',
      meta: res.meta }
    if (data.id && kbIds.value.length) {
      try {
        await api(`/agents/${data.id}/knowledge-bases`, { method: 'PUT', body: { kb_ids: kbIds.value } })
      } catch {
        kbFailed.value = true
      }
    }
    step.value = 'done'
  } catch (err: unknown) {
    toast.add({ title: 'Couldn’t install', description: getErrorMessage(err, 'Please try again.'), color: 'error' })
  }
}

function tryExample() {
  if (!result.value) return
  const task = props.listing.example?.input ?? props.listing.evals[0]?.input
  open.value = false
  navigateTo({ path: `/agents/${result.value.id}`, query: task ? { task } : {}, hash: '#run' })
}

function openResult() {
  if (!result.value) return
  open.value = false
  navigateTo(result.value.kind === 'prompt' ? '/prompt-library' : `/agents/${result.value.id}`)
}

watch(open, (isOpen) => {
  if (isOpen) {
    step.value = isPrompt.value ? 'setup' : 'check'
    result.value = null
    kbFailed.value = false
    name.value = props.listing.name
  }
})

const title = computed(() => step.value === 'done'
  ? (isPrompt.value ? 'Added to your prompts' : 'Your agent is ready')
  : `Use ${props.listing.name}`)
</script>

<template>
  <UModal
    v-model:open="open"
    :title="title"
    :description="step === 'check' ? 'Step 1 of 2 — what it needs from your account' : step === 'setup' ? (isPrompt ? 'It goes into your Prompt Library.' : 'Step 2 of 2 — set it up') : undefined"
    :ui="{ content: 'primary-aa sm:max-w-lg' }"
  >
    <template #body>
      <!-- 1 · Check -->
      <div
        v-if="step === 'check'"
        class="space-y-4"
      >
        <div
          v-if="checking"
          class="space-y-2"
        >
          <USkeleton
            v-for="i in 3"
            :key="i"
            class="h-8 rounded-lg"
          />
        </div>
        <UAlert
          v-else-if="checkFailed"
          color="error"
          variant="subtle"
          title="Couldn’t check your account"
          description="Close this and try again."
        />
        <template v-else-if="check">
          <section>
            <h3 class="mb-2 text-sm font-medium text-highlighted">
              Tools
            </h3>
            <p
              v-if="!check.tools.length"
              class="text-sm text-toned"
            >
              It uses no tools.
            </p>
            <ul class="space-y-1.5">
              <li
                v-for="t in check.tools"
                :key="t.name"
                class="flex items-center gap-2 text-sm"
              >
                <UIcon
                  :name="t.status === 'ok' ? 'i-lucide-circle-check' : t.status === 'needs_plan' ? 'i-lucide-lock' : 'i-lucide-circle-minus'"
                  :class="t.status === 'ok' ? 'text-success' : 'text-warning'"
                  class="size-4 shrink-0"
                />
                <span class="text-highlighted">{{ toolLabel(t.name) }}</span>
                <span
                  v-if="t.status === 'needs_plan'"
                  class="text-toned"
                >— needs Pro; left out on your plan</span>
                <span
                  v-else-if="t.status === 'unavailable'"
                  class="text-toned"
                >— not available; left out</span>
              </li>
            </ul>
          </section>

          <section v-if="check.secrets.length">
            <h3 class="mb-2 text-sm font-medium text-highlighted">
              Secrets
            </h3>
            <ul class="space-y-1.5">
              <li
                v-for="s in check.secrets"
                :key="s.name"
                class="flex items-center gap-2 text-sm"
              >
                <UIcon
                  :name="s.have ? 'i-lucide-circle-check' : 'i-lucide-circle-alert'"
                  :class="s.have ? 'text-success' : 'text-warning'"
                  class="size-4 shrink-0"
                />
                <code class="text-highlighted">{{ s.name }}</code>
                <span
                  v-if="!s.have"
                  class="text-toned"
                >— add it in <ULink
                  to="/settings/secrets"
                  class="text-primary underline"
                >Secrets</ULink></span>
              </li>
            </ul>
          </section>

          <section v-if="check.apps?.length">
            <h3 class="mb-2 text-sm font-medium text-highlighted">
              Apps
            </h3>
            <ul class="space-y-1.5">
              <li
                v-for="a in check.apps"
                :key="a.key"
                class="flex flex-wrap items-center gap-2 text-sm"
                data-testid="install-app"
              >
                <UIcon
                  :name="a.icon"
                  class="size-4 shrink-0"
                  aria-hidden="true"
                />
                <span class="text-highlighted">{{ a.name }}</span>
                <span
                  v-if="a.connected"
                  class="text-toned"
                >— connected; {{ a.tools ? `its ${a.tools} action${a.tools === 1 ? '' : 's'} on join the agent` : 'turn on its actions in Apps to give them to the agent' }}</span>
                <span
                  v-else
                  class="text-toned"
                >— optional, not connected. <ULink
                  :to="`/apps/${a.key}?return=${encodeURIComponent($route.fullPath)}`"
                  class="text-primary underline"
                >Connect it</ULink></span>
              </li>
            </ul>
          </section>

          <section v-if="check.knowledge">
            <h3 class="mb-1 text-sm font-medium text-highlighted">
              Knowledge
            </h3>
            <p class="text-sm text-toned">
              {{ check.knowledge }} You choose it in the next step.
            </p>
          </section>

          <UAlert
            v-if="missing.length || missingSecrets.length"
            color="warning"
            variant="subtle"
            icon="i-lucide-info"
            :description="missing.length
              ? 'It still installs; the steps that need what’s missing won’t work until you have it.'
              : 'It still installs; add the secrets before you run it.'"
          />

          <p
            v-if="check.installs.length"
            class="text-sm text-toned"
          >
            You already have it:
            <template
              v-for="(i, n) in check.installs"
              :key="i.agent_id ?? i.prompt_template_id ?? n"
            >
              <ULink
                v-if="i.agent_id"
                :to="`/agents/${i.agent_id}`"
                class="text-primary underline"
              >{{ i.name }}</ULink><span v-if="n < check.installs.length - 1">, </span>
            </template>
            — installing again makes another copy.
          </p>
        </template>
      </div>

      <!-- 2 · Set up -->
      <div
        v-else-if="step === 'setup'"
        class="space-y-5"
      >
        <UFormField
          label="Name"
          name="name"
        >
          <UInput
            v-model="name"
            :maxlength="200"
            class="w-full"
          />
        </UFormField>

        <UFormField
          v-if="canMakeOrgAgent && !isPrompt"
          label="Whose agent"
          name="org_agent"
          :description="orgAgent
            ? `${org?.name}'s: it runs on the organization's credits and uses its tools and secrets.`
            : 'Yours: it runs on your credits and uses your tools and secrets.'"
        >
          <div class="flex items-center gap-3">
            <USwitch
              v-model="orgAgent"
              aria-label="Make it the organization's agent"
            />
            <span class="text-sm">{{ orgAgent ? org?.name : 'Yours' }}</span>
          </div>
        </UFormField>

        <UFormField
          v-if="!isPrompt && usableTools.length"
          label="Ask me before it uses"
          name="ask_before"
          description="On by default for everything that sends, posts or calls outside Heedpilot. You can change it later in the agent's settings."
        >
          <div class="mt-1 grid grid-cols-1 gap-2 sm:grid-cols-2">
            <UCheckbox
              v-for="tool in usableTools"
              :key="tool"
              :model-value="askBefore.includes(tool)"
              :label="toolLabel(tool)"
              @update:model-value="(on) => askBefore = on ? [...askBefore, tool] : askBefore.filter(t => t !== tool)"
            />
          </div>
        </UFormField>

        <UFormField
          v-if="needsKnowledge"
          label="Knowledge bases"
          name="kb_ids"
          :description="listing.requirements.knowledge ?? undefined"
        >
          <USelectMenu
            v-model="kbIds"
            :items="kbOptions"
            value-key="value"
            multiple
            placeholder="Choose knowledge bases"
            class="w-full"
          />
          <template
            v-if="!kbOptions.length"
            #help
          >
            You have none yet — <ULink
              to="/knowledge-bases/new"
              class="text-primary underline"
            >create one</ULink>, then attach it from the agent's Knowledge tab.
          </template>
        </UFormField>

        <UFormField
          v-if="!isPrompt && check?.tests"
          name="add_tests"
        >
          <UCheckbox
            v-model="addTests"
            :disabled="!check.tests_available"
            :label="`Add its ${check.tests} test${check.tests === 1 ? '' : 's'} to the agent's Evals`"
            :description="check.tests_available ? 'Run them any time to check it still works after you change it.' : 'Tests come with the Pro and Business plans.'"
          />
        </UFormField>
      </div>

      <!-- 3 · Done -->
      <div
        v-else-if="result"
        class="space-y-3"
      >
        <div class="flex items-center gap-3">
          <div class="flex size-10 items-center justify-center rounded-full bg-success/10 text-success">
            <UIcon
              name="i-lucide-check"
              class="size-5"
            />
          </div>
          <p class="text-sm text-highlighted">
            {{ result.kind === 'prompt' ? `“${result.name}” is in your Prompt Library.` : `“${result.name}” is in your agents.` }}
          </p>
        </div>
        <ul
          v-if="result.kind === 'agent'"
          class="space-y-1.5 text-sm text-toned"
        >
          <li v-if="result.meta.asks_before.length">
            <UIcon
              name="i-lucide-shield-check"
              class="mr-1 size-4 align-text-bottom text-success"
            />It asks you before using {{ result.meta.asks_before.map(toolLabel).join(', ') }}.
          </li>
          <li v-if="result.meta.tests">
            <UIcon
              name="i-lucide-flask-conical"
              class="mr-1 size-4 align-text-bottom"
            />{{ result.meta.tests }} test{{ result.meta.tests === 1 ? '' : 's' }} added to its Evals.
          </li>
          <li v-if="result.meta.needs_plan.length || result.meta.left_out.length">
            <UIcon
              name="i-lucide-circle-minus"
              class="mr-1 size-4 align-text-bottom text-warning"
            />Left out: {{ [...result.meta.needs_plan, ...result.meta.left_out].map(toolLabel).join(', ') }}.
          </li>
          <li v-if="kbIds.length && !kbFailed">
            <UIcon
              name="i-lucide-database"
              class="mr-1 size-4 align-text-bottom"
            />{{ kbIds.length }} knowledge base{{ kbIds.length === 1 ? '' : 's' }} attached.
          </li>
          <li
            v-if="kbFailed"
            class="text-warning"
          >
            The knowledge bases couldn’t be attached — attach them from the agent’s Knowledge tab.
          </li>
        </ul>
      </div>
    </template>

    <template #footer>
      <div class="flex w-full justify-end gap-2">
        <template v-if="step === 'check'">
          <UButton
            color="neutral"
            variant="ghost"
            @click="open = false"
          >
            Cancel
          </UButton>
          <UButton
            :disabled="!check"
            trailing-icon="i-lucide-arrow-right"
            @click="step = 'setup'"
          >
            Continue
          </UButton>
        </template>
        <template v-else-if="step === 'setup'">
          <UButton
            v-if="!isPrompt"
            color="neutral"
            variant="ghost"
            @click="step = 'check'"
          >
            Back
          </UButton>
          <UButton
            :loading="install.isPending.value"
            :disabled="!name.trim()"
            icon="i-lucide-download"
            @click="onInstall"
          >
            {{ isPrompt ? 'Add to my prompts' : 'Install' }}
          </UButton>
        </template>
        <template v-else>
          <UButton
            v-if="result?.kind === 'agent'"
            color="neutral"
            variant="outline"
            icon="i-lucide-play"
            @click="tryExample"
          >
            Try it
          </UButton>
          <UButton
            trailing-icon="i-lucide-arrow-right"
            @click="openResult"
          >
            {{ result?.kind === 'prompt' ? 'Open Prompt Library' : 'Open agent' }}
          </UButton>
        </template>
      </div>
    </template>
  </UModal>
</template>
