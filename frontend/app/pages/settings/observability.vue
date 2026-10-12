<script setup lang="ts">
import type { TraceExport } from '~/types/traceExport'
import {
  useTraceExportsQuery, useCreateTraceExportMutation, useUpdateTraceExportMutation,
  useDeleteTraceExportMutation, useTestTraceExportMutation
} from '~/queries/useTraceExports'
import { getErrorMessage } from '~/utils/error'
import { formatTimeAgo } from '~/utils/formatters'

definePageMeta({ middleware: 'auth' })

const toast = useToast()
const { data, isLoading } = useTraceExportsQuery()
const createMutation = useCreateTraceExportMutation()
const updateMutation = useUpdateTraceExportMutation()
const deleteMutation = useDeleteTraceExportMutation()
const testMutation = useTestTraceExportMutation()

const destinations = computed(() => data.value?.data ?? [])
const MAX = 3

type PresetId = 'langfuse-eu' | 'langfuse-us' | 'langsmith-us' | 'langsmith-eu' | 'honeycomb' | 'grafana' | 'custom'
interface Preset { id: PresetId, label: string, endpoint: string, help: string }
const PRESETS: Preset[] = [
  { id: 'langfuse-eu', label: 'Langfuse Cloud (EU)', endpoint: 'https://cloud.langfuse.com/api/public/otel', help: 'Project settings → API keys.' },
  { id: 'langfuse-us', label: 'Langfuse Cloud (US)', endpoint: 'https://us.cloud.langfuse.com/api/public/otel', help: 'Project settings → API keys.' },
  { id: 'langsmith-us', label: 'LangSmith (US)', endpoint: 'https://api.smith.langchain.com/otel', help: 'Settings → API keys. LangSmith accepts a trace before it processes it: open the project to confirm it arrived.' },
  { id: 'langsmith-eu', label: 'LangSmith (EU)', endpoint: 'https://eu.api.smith.langchain.com/otel', help: 'Settings → API keys. LangSmith accepts a trace before it processes it: open the project to confirm it arrived.' },
  { id: 'honeycomb', label: 'Honeycomb', endpoint: 'https://api.honeycomb.io', help: 'Environment settings → API keys (ingest key).' },
  { id: 'grafana', label: 'Grafana Cloud', endpoint: '', help: 'Stack → OpenTelemetry → Configure: the OTLP endpoint, instance ID and a token.' },
  { id: 'custom', label: 'Other (OTLP/HTTP)', endpoint: '', help: 'Any OpenTelemetry Collector or backend that accepts OTLP/HTTP JSON (Datadog via the Agent or a Collector).' }
]

const showForm = ref(false)
const form = reactive({
  preset: 'langfuse-eu' as PresetId,
  name: 'Langfuse',
  endpoint: PRESETS[0]!.endpoint,
  user: '', // Langfuse public key / Grafana instance ID
  secret: '', // Langfuse secret key / Grafana token / Honeycomb or LangSmith key
  project: '', // LangSmith project (optional)
  headers: [{ name: '', value: '' }] as { name: string, value: string }[],
  include_content: false
})
const preset = computed(() => PRESETS.find(p => p.id === form.preset)!)
const presetItems = PRESETS.map(p => ({ label: p.label, value: p.id }))

watch(() => form.preset, (id) => {
  const p = PRESETS.find(x => x.id === id)!
  form.endpoint = p.endpoint
  form.name = id.startsWith('langfuse') ? 'Langfuse' : id.startsWith('langsmith') ? 'LangSmith' : id === 'custom' ? '' : p.label
  form.user = ''
  form.secret = ''
  form.project = ''
})

function basic(user: string, secret: string): string {
  return `Basic ${btoa(`${user}:${secret}`)}`
}

const builtHeaders = computed<Record<string, string>>(() => {
  switch (form.preset) {
    case 'langfuse-eu':
    case 'langfuse-us':
    case 'grafana':
      return form.user && form.secret ? { Authorization: basic(form.user.trim(), form.secret.trim()) } : {}
    case 'langsmith-us':
    case 'langsmith-eu':
      if (!form.secret) return {}
      return { 'x-api-key': form.secret.trim(), ...(form.project.trim() ? { 'Langsmith-Project': form.project.trim() } : {}) }
    case 'honeycomb':
      return form.secret ? { 'x-honeycomb-team': form.secret.trim() } : {}
    default:
      return Object.fromEntries(form.headers.filter(h => h.name.trim()).map(h => [h.name.trim(), h.value]))
  }
})

const canSave = computed(() => {
  if (!form.name.trim() || !/^https?:\/\//.test(form.endpoint.trim())) return false
  if (form.preset === 'custom') return true
  return form.preset === 'honeycomb' || form.preset.startsWith('langsmith') ? !!form.secret : !!form.user && !!form.secret
})

function resetForm() {
  form.preset = 'langfuse-eu'
  form.name = 'Langfuse'
  form.endpoint = PRESETS[0]!.endpoint
  form.user = ''
  form.secret = ''
  form.project = ''
  form.headers = [{ name: '', value: '' }]
  form.include_content = false
}

async function onCreate() {
  try {
    await createMutation.mutateAsync({
      name: form.name.trim(), endpoint: form.endpoint.trim(), headers: builtHeaders.value, include_content: form.include_content
    })
    toast.add({ title: 'Destination added', description: 'Send a test trace to check it.', color: 'success' })
    showForm.value = false
    resetForm()
  } catch (err) {
    toast.add({ title: 'Failed to add destination', description: getErrorMessage(err), color: 'error' })
  }
}

async function onToggle(d: TraceExport, field: 'enabled' | 'include_content', value: boolean) {
  try {
    await updateMutation.mutateAsync({ id: d.id, data: { [field]: value } })
  } catch (err) {
    toast.add({ title: 'Failed to save', description: getErrorMessage(err), color: 'error' })
  }
}

async function onTest(d: TraceExport) {
  try {
    const res = await testMutation.mutateAsync(d.id)
    const r = res.data
    toast.add(r.ok
      ? { title: 'Test trace sent', description: `Trace ID ${r.trace_id}`, color: 'success' }
      : { title: 'Test failed', description: r.message, color: 'error' })
  } catch (err) {
    toast.add({ title: 'Test failed', description: getErrorMessage(err), color: 'error' })
  }
}

const deleteTarget = ref<TraceExport | null>(null)
async function onDelete() {
  if (!deleteTarget.value) return
  try {
    await deleteMutation.mutateAsync(deleteTarget.value.id)
    toast.add({ title: 'Destination deleted', color: 'success' })
  } catch (err) {
    toast.add({ title: 'Failed to delete', description: getErrorMessage(err), color: 'error' })
  } finally {
    deleteTarget.value = null
  }
}

const features = [
  { icon: 'i-lucide-git-branch', title: 'OpenTelemetry', desc: 'GenAI semantic conventions' },
  { icon: 'i-lucide-timer', title: 'Every step', desc: 'Model calls, tools, tokens, cost' },
  { icon: 'i-lucide-eye-off', title: 'Content opt-in', desc: 'Prompts sent only if you allow' },
  { icon: 'i-lucide-lock-keyhole', title: 'Encrypted keys', desc: 'Header values never shown again' }
]
</script>

<template>
  <UDashboardPanel id="observability">
    <template #header>
      <UDashboardNavbar title="Observability">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            to="/settings"
            icon="i-lucide-arrow-left"
            color="neutral"
            variant="ghost"
            size="sm"
          >
            Settings
          </UButton>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="max-w-3xl space-y-6">
        <div class="rounded-xl border border-default bg-default p-5 sm:p-6">
          <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div class="flex items-center gap-4 min-w-0">
              <div class="flex items-center justify-center size-12 rounded-xl shrink-0 bg-emerald-100 dark:bg-emerald-900/30">
                <UIcon
                  name="i-lucide-activity"
                  class="size-6 text-emerald-600 dark:text-emerald-400"
                />
              </div>
              <div class="min-w-0">
                <h2 class="text-lg font-bold">
                  Trace Export
                </h2>
                <p class="text-sm text-muted mt-0.5">
                  Every run of your agents becomes an OpenTelemetry trace in the tool your team already uses.
                </p>
              </div>
            </div>
            <UButton
              v-if="!showForm"
              label="Add Destination"
              icon="i-lucide-plus"
              size="sm"
              class="shrink-0"
              :disabled="destinations.length >= MAX"
              data-testid="trace-add"
              @click="showForm = true"
            />
          </div>
        </div>

        <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <div
            v-for="feat in features"
            :key="feat.title"
            class="flex flex-col items-center text-center gap-2 rounded-xl border border-default bg-default p-4"
          >
            <div class="flex items-center justify-center size-10 rounded-xl bg-emerald-100 dark:bg-emerald-900/30">
              <UIcon
                :name="feat.icon"
                class="size-5 text-emerald-600 dark:text-emerald-400"
              />
            </div>
            <div>
              <p class="text-xs font-semibold">
                {{ feat.title }}
              </p>
              <p class="text-[11px] text-muted leading-tight mt-0.5">
                {{ feat.desc }}
              </p>
            </div>
          </div>
        </div>

        <!-- Add form -->
        <div
          v-if="showForm"
          class="rounded-xl border border-default bg-default p-5 sm:p-6 space-y-4"
          data-testid="trace-form"
        >
          <p class="text-sm font-semibold">
            New destination
          </p>
          <div class="grid sm:grid-cols-2 gap-3">
            <UFormField label="Service">
              <USelect
                v-model="form.preset"
                :items="presetItems"
                class="w-full"
                data-testid="trace-preset"
              />
            </UFormField>
            <UFormField label="Name">
              <UInput
                v-model="form.name"
                maxlength="100"
                class="w-full"
                data-testid="trace-name"
              />
            </UFormField>
          </div>
          <UFormField
            label="OTLP endpoint"
            :help="`${preset.help} '/v1/traces' is added if missing.`"
          >
            <UInput
              v-model="form.endpoint"
              placeholder="https://otlp.example.com"
              maxlength="500"
              class="w-full"
              data-testid="trace-endpoint"
            />
          </UFormField>

          <div
            v-if="form.preset.startsWith('langfuse') || form.preset === 'grafana'"
            class="grid sm:grid-cols-2 gap-3"
          >
            <UFormField :label="form.preset === 'grafana' ? 'Instance ID' : 'Public key'">
              <UInput
                v-model="form.user"
                class="w-full"
                autocomplete="off"
                data-testid="trace-user"
              />
            </UFormField>
            <UFormField :label="form.preset === 'grafana' ? 'Token' : 'Secret key'">
              <UInput
                v-model="form.secret"
                type="password"
                class="w-full"
                autocomplete="new-password"
                data-testid="trace-secret"
              />
            </UFormField>
          </div>
          <div
            v-else-if="form.preset.startsWith('langsmith')"
            class="grid sm:grid-cols-2 gap-3"
          >
            <UFormField label="API key">
              <UInput
                v-model="form.secret"
                type="password"
                class="w-full"
                autocomplete="new-password"
                data-testid="trace-secret"
              />
            </UFormField>
            <UFormField
              label="Project"
              help="Optional. Traces go to the default project when empty."
            >
              <UInput
                v-model="form.project"
                maxlength="100"
                class="w-full"
                autocomplete="off"
                data-testid="trace-project"
              />
            </UFormField>
          </div>
          <UFormField
            v-else-if="form.preset === 'honeycomb'"
            label="API key"
          >
            <UInput
              v-model="form.secret"
              type="password"
              class="w-full"
              autocomplete="new-password"
            />
          </UFormField>
          <div
            v-else
            class="space-y-2"
          >
            <p class="text-xs font-semibold">
              Headers <span class="font-normal text-muted">(e.g. Authorization)</span>
            </p>
            <div
              v-for="(h, i) in form.headers"
              :key="i"
              class="flex gap-2"
            >
              <UInput
                v-model="h.name"
                placeholder="Header name"
                class="w-2/5"
                size="sm"
              />
              <UInput
                v-model="h.value"
                placeholder="Value"
                type="password"
                autocomplete="new-password"
                class="flex-1 min-w-0"
                size="sm"
              />
              <UButton
                icon="i-lucide-x"
                size="sm"
                color="neutral"
                variant="ghost"
                aria-label="Remove header"
                @click="form.headers.splice(i, 1)"
              />
            </div>
            <UButton
              v-if="form.headers.length < 10"
              label="Add header"
              icon="i-lucide-plus"
              size="xs"
              variant="outline"
              color="neutral"
              @click="form.headers.push({ name: '', value: '' })"
            />
          </div>

          <div class="flex items-start gap-3 rounded-lg bg-muted/40 p-3">
            <USwitch
              v-model="form.include_content"
              data-testid="trace-content"
            />
            <div class="text-xs">
              <p class="font-semibold">
                Include prompts and outputs
              </p>
              <p class="text-muted mt-0.5">
                Off: only timings, models, tokens, cost and status are sent. On: tasks, answers and tool
                arguments/results too (up to 4 KB each). Secrets, and PII hidden by an agent's guardrails, stay hidden.
              </p>
            </div>
          </div>

          <div class="flex justify-end gap-2">
            <UButton
              label="Cancel"
              color="neutral"
              variant="ghost"
              size="sm"
              @click="showForm = false; resetForm()"
            />
            <UButton
              label="Add"
              icon="i-lucide-check"
              size="sm"
              :disabled="!canSave"
              :loading="createMutation.isPending.value"
              data-testid="trace-save"
              @click="onCreate"
            />
          </div>
        </div>

        <div
          v-if="isLoading"
          class="space-y-3"
        >
          <USkeleton class="h-24 rounded-xl" />
        </div>

        <div
          v-else-if="!destinations.length && !showForm"
          class="rounded-xl border border-dashed border-default p-8 text-center text-sm text-muted"
        >
          No destinations yet. Add Langfuse, LangSmith, Grafana, Honeycomb or your own OpenTelemetry Collector.
        </div>

        <div
          v-for="d in destinations"
          :key="d.id"
          class="rounded-xl border border-default bg-default p-5 space-y-3"
          data-testid="trace-destination"
        >
          <div class="flex flex-wrap items-start justify-between gap-3">
            <div class="min-w-0">
              <div class="flex flex-wrap items-center gap-2">
                <p class="text-sm font-semibold wrap-anywhere">
                  {{ d.name }}
                </p>
                <UBadge
                  v-if="d.last_status"
                  :label="d.last_status === 'ok' ? 'Working' : 'Failing'"
                  :color="d.last_status === 'ok' ? 'success' : 'error'"
                  variant="subtle"
                  size="sm"
                />
              </div>
              <p class="text-xs text-muted font-mono mt-1 wrap-anywhere">
                {{ d.endpoint }}
              </p>
              <p
                v-if="d.header_names.length"
                class="text-xs text-muted mt-1"
              >
                Headers: {{ d.header_names.join(', ') }} <span class="opacity-70">(values hidden)</span>
              </p>
            </div>
            <div class="flex items-center gap-1 shrink-0">
              <UButton
                label="Send test trace"
                icon="i-lucide-send"
                size="xs"
                variant="outline"
                color="neutral"
                :loading="testMutation.isPending.value && testMutation.variables.value === d.id"
                data-testid="trace-test"
                @click="onTest(d)"
              />
              <UButton
                icon="i-lucide-trash-2"
                size="xs"
                variant="ghost"
                color="error"
                aria-label="Delete destination"
                @click="deleteTarget = d"
              />
            </div>
          </div>
          <p
            v-if="d.last_status === 'error' && d.last_error"
            class="text-xs text-error wrap-anywhere"
          >
            {{ d.last_error }}
          </p>
          <p
            v-if="d.last_export_at"
            class="text-[11px] text-muted"
          >
            Last sent {{ formatTimeAgo(d.last_export_at) }}
          </p>
          <div class="flex flex-wrap gap-x-6 gap-y-2 pt-1">
            <label class="flex items-center gap-2 text-xs">
              <USwitch
                :model-value="d.enabled"
                size="sm"
                @update:model-value="v => onToggle(d, 'enabled', v)"
              />
              Send traces
            </label>
            <label class="flex items-center gap-2 text-xs">
              <USwitch
                :model-value="d.include_content"
                size="sm"
                @update:model-value="v => onToggle(d, 'include_content', v)"
              />
              Include prompts and outputs
            </label>
          </div>
        </div>
      </div>

      <UModal
        :open="!!deleteTarget"
        title="Delete destination?"
        :description="`Traces will no longer be sent to ${deleteTarget?.name ?? ''}.`"
        @update:open="v => { if (!v) deleteTarget = null }"
      >
        <template #footer>
          <div class="flex justify-end gap-2 w-full">
            <UButton
              label="Cancel"
              color="neutral"
              variant="ghost"
              @click="deleteTarget = null"
            />
            <UButton
              label="Delete"
              color="error"
              :loading="deleteMutation.isPending.value"
              @click="onDelete"
            />
          </div>
        </template>
      </UModal>
    </template>
  </UDashboardPanel>
</template>
