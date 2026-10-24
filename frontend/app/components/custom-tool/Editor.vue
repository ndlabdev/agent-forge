<script setup lang="ts">
import type { CustomToolOut, CustomToolTestResponse } from '~/types/custom-tool'
import { getErrorCode, getErrorMessage } from '~/utils/error'
import { authConfigOf, emptyAuth, MCP_RISK, type McpAuthState } from '~/utils/mcp'
import {
  hasBody, headerProblem, jsonStrings, METHODS, nameProblem, paramsFromSchema, parseCurl, recordFromRows,
  riskOf, rowsFromRecord, schemaFromParams, slugify, toolChecks, type KeyValue, type Method, type ParamRow
} from '~/utils/customTool'

/** Write or change a custom tool (docs/CUSTOM_TOOLS_PLAN.md CT2): the
 * request in parts, its parameters, its sign-in, checks as you write, and
 * a try before saving. */
const props = defineProps<{ initial?: CustomToolOut | null }>()
const emit = defineEmits<{ saved: [tool: CustomToolOut] }>()

const toast = useToast()
const { org, isManager } = useOrgRole()
const editing = computed(() => !!props.initial)
const create = useCreateCustomToolMutation()
const update = useUpdateCustomToolMutation(() => props.initial?.id ?? '')
const tryIt = useTryCustomToolMutation()

// ── The tool ─────────────────────────────────────────────
const t = props.initial
const displayName = ref(t?.display_name ?? '')
const name = ref(t?.name ?? '')
const nameTouched = ref(!!t)
const description = ref(t?.description ?? '')
const method = ref<Method>((t?.http_method ?? 'GET') as Method)
const url = ref(t?.url_template ?? 'https://')
const query = ref<KeyValue[]>(rowsFromRecord(t?.query_params_template))
const headers = ref<KeyValue[]>(rowsFromRecord(t?.headers_template))
const bodyText = ref(t?.body_template ? JSON.stringify(t.body_template, null, 2) : '')
const params = ref<ParamRow[]>(paramsFromSchema(t?.input_schema))
const auth = ref<McpAuthState>(emptyAuth((t?.auth_type as McpAuthState['type']) || 'none'))
const timeout = ref(t?.timeout_seconds ?? 15)
const askBefore = ref<boolean>(t?.ask_before ?? false)
const askTouched = ref(!!t)
const whose = ref<'mine' | 'org'>('mine')

watch(displayName, (v) => {
  if (!nameTouched.value) name.value = v.trim() ? slugify(v) : ''
})
// Tools that change things ask first, unless the person decided (Q2).
watch(method, (m) => {
  if (!askTouched.value) askBefore.value = m !== 'GET'
}, { immediate: true })

const scope = computed(() => (t ? t.scope === 'org' : whose.value === 'org') ? 'org' as const : 'personal' as const)
const { data: secretsData } = useSecretsQuery()
const secrets = computed(() => (secretsData.value?.data ?? []).filter(s => s.is_active && s.scope === scope.value).map(s => s.name))
const paramNames = computed(() => params.value.map(p => p.name.trim()).filter(Boolean))

const body = computed<{ value: unknown, problem: string | null }>(() => {
  if (!hasBody(method.value) || !bodyText.value.trim()) return { value: null, problem: null }
  try {
    const v = JSON.parse(bodyText.value)
    if (typeof v !== 'object' || v === null) return { value: null, problem: 'The body must be a JSON object or array' }
    return { value: v, problem: null }
  } catch {
    return { value: null, problem: 'The body isn\'t valid JSON' }
  }
})

const checks = computed(() => toolChecks({
  url: url.value,
  method: method.value,
  params: params.value,
  texts: [...query.value.map(r => r.value), ...headers.value.map(r => r.value), ...jsonStrings(body.value.value)],
  secrets: secrets.value,
  description: description.value,
  bodyProblem: body.value.problem
}))
const blocking = computed(() => checks.value.filter(c => c.level === 'block' && !c.ok))
const rowProblems = computed(() => headers.value.some(r => headerProblem(r)) || query.value.some(r => !r.name.trim() && !!r.value))
const basicsProblem = computed(() => {
  if (!displayName.value.trim()) return 'Give it a name'
  if (!editing.value && nameProblem(name.value)) return nameProblem(name.value)
  if (!description.value.trim()) return 'Say what it does — the model reads this'
  return null
})
const canSave = computed(() => !blocking.value.length && !rowProblems.value && !basicsProblem.value)

function addAsParams(names: string[]) {
  params.value = [...params.value, ...names.map(n => ({ name: n, type: 'string' as const, required: true, description: '', choices: '' }))]
}

// ── From cURL ────────────────────────────────────────────
const curl = ref('')
function fromCurl() {
  const r = parseCurl(curl.value)
  if (!r) {
    toast.add({ title: 'No URL in that command', color: 'error' })
    return
  }
  method.value = r.method
  url.value = r.url
  query.value = r.query
  headers.value = r.headers.filter(h => h.name.toLowerCase() !== 'content-type' || !r.body)
  if (r.body) {
    try {
      bodyText.value = JSON.stringify(JSON.parse(r.body), null, 2)
    } catch {
      bodyText.value = r.body
    }
  }
  if (r.bearer) auth.value = { ...emptyAuth('bearer'), token: r.bearer }
  else if (r.basic) auth.value = { ...emptyAuth('basic'), ...r.basic }
  curl.value = ''
  toast.add({
    title: 'Filled in from cURL',
    description: 'Turn the parts the model should choose into {{parameters}}, and move keys into Secrets.',
    color: 'success'
  })
}

// ── Save ─────────────────────────────────────────────────
function draft() {
  return {
    display_name: displayName.value.trim(),
    description: description.value.trim(),
    http_method: method.value,
    url_template: url.value.trim(),
    headers_template: recordFromRows(headers.value),
    query_params_template: query.value.some(r => r.name.trim()) ? recordFromRows(query.value) : null,
    body_template: body.value.value as Record<string, unknown> | null,
    input_schema: schemaFromParams(params.value),
    auth_type: auth.value.type === 'none' ? null : auth.value.type,
    timeout_seconds: timeout.value,
    ask_before: askBefore.value
  }
}

const saved = ref(false)
async function save() {
  if (!canSave.value) return
  try {
    const authConfig = authConfigOf(auth.value)
    if (editing.value) {
      const res = await update.mutateAsync({ ...draft(), ...(authConfig ? { auth_config: authConfig } : {}) })
      saved.value = true
      toast.add({ title: 'Saved', description: t?.used_by ? `Its ${t.used_by} agent${t.used_by === 1 ? '' : 's'} use the new version from their next run.` : undefined, color: 'success' })
      emit('saved', res.data)
    } else {
      const res = await create.mutateAsync({
        ...draft(), name: name.value, auth_config: authConfig, org_tool: whose.value === 'org', test_payload: lastArgs.value
      })
      saved.value = true
      toast.add({ title: `${res.data.display_name} added`, description: 'Add it to an agent from its Configuration → Tools.', color: 'success' })
      emit('saved', res.data)
    }
  } catch (err: unknown) {
    const code = getErrorCode(err)
    toast.add({
      title: code === 'NAME_EXISTS' ? 'That name is taken here' : 'Couldn\'t save it',
      description: getErrorMessage(err, ''),
      color: 'error'
    })
  }
}

// ── Try it ───────────────────────────────────────────────
const tryResult = ref<CustomToolTestResponse | null>(null)
const lastArgs = ref<Record<string, unknown> | null>(t?.test_payload ?? null)
async function run(args: Record<string, unknown>) {
  lastArgs.value = args
  tryResult.value = null
  try {
    const authConfig = authConfigOf(auth.value)
    const res = await tryIt.mutateAsync({
      tool: { ...draft(), name: name.value || 'draft_tool', auth_config: authConfig, org_tool: whose.value === 'org' },
      input_params: args,
      tool_id: t?.id ?? null
    })
    tryResult.value = res.data
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t try it', description: getErrorMessage(err, ''), color: 'error' })
  }
}

const dirty = computed(() => !saved.value && JSON.stringify(draft()) !== initialDraft)
const initialDraft = JSON.stringify(draft())
onBeforeRouteLeave(() => !dirty.value || window.confirm('Leave without saving this tool?'))
defineExpose({ dirty })

const METHOD_ITEMS = METHODS.map(m => ({ label: m, value: m }))
const TIMEOUTS = [5, 10, 15, 20, 30].map(s => ({ label: `${s} s`, value: s }))
const ICON = { block: 'i-lucide-circle-x', warn: 'i-lucide-triangle-alert', tip: 'i-lucide-lightbulb' }
</script>

<template>
  <div
    class="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_22rem] gap-6 items-start"
    data-testid="tool-editor"
  >
    <div class="space-y-5 min-w-0">
      <!-- From cURL -->
      <details
        v-if="!editing"
        class="rounded-2xl border border-default p-4"
      >
        <summary class="cursor-pointer text-sm font-medium">
          Start from a cURL command
        </summary>
        <div class="mt-3 space-y-2">
          <UTextarea
            v-model="curl"
            :rows="4"
            placeholder="curl -X POST https://api.example.com/v1/items -H 'Authorization: Bearer …' -d '{&quot;name&quot;: &quot;…&quot;}'"
            aria-label="cURL command"
            class="w-full font-mono"
          />
          <UButton
            size="sm"
            color="neutral"
            variant="outline"
            label="Fill in"
            :disabled="!curl.trim()"
            @click="fromCurl"
          />
        </div>
      </details>

      <!-- Basics -->
      <section
        class="rounded-2xl border border-default p-4 sm:p-5 space-y-4"
        aria-labelledby="ct-basics"
      >
        <h2
          id="ct-basics"
          class="text-base font-semibold"
        >
          What it is
        </h2>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <UFormField
            label="Name"
            required
          >
            <UInput
              v-model="displayName"
              placeholder="e.g. Get weather"
              maxlength="100"
              class="w-full"
            />
          </UFormField>
          <UFormField
            label="Tool name"
            :help="editing ? 'Agents know it by this name; it can\'t change.' : 'What agents and the model call it.'"
            :error="!editing && name ? nameProblem(name) ?? undefined : undefined"
          >
            <UInput
              v-model="name"
              :disabled="editing"
              placeholder="get_weather"
              maxlength="50"
              class="w-full font-mono"
              @update:model-value="nameTouched = true"
            />
          </UFormField>
        </div>
        <UFormField
          label="When to use it"
          required
          help="The model reads this to decide when to call it — say what it does and what it returns."
        >
          <UTextarea
            v-model="description"
            :rows="3"
            maxlength="2000"
            placeholder="Gets the current weather for a city. Returns temperature (°C), wind and a short summary."
            class="w-full"
          />
        </UFormField>
      </section>

      <!-- Request -->
      <section
        class="rounded-2xl border border-default p-4 sm:p-5 space-y-4"
        aria-labelledby="ct-request"
      >
        <h2
          id="ct-request"
          class="text-base font-semibold"
        >
          The request
        </h2>
        <div class="flex flex-col sm:flex-row gap-2">
          <USelect
            v-model="method"
            :items="METHOD_ITEMS"
            aria-label="Method"
            class="sm:w-32"
          />
          <UInput
            v-model="url"
            placeholder="https://api.example.com/v1/items/{{id}}"
            aria-label="URL"
            class="flex-1 min-w-0 font-mono"
          />
        </div>
        <p class="text-xs text-toned">
          Put <span class="font-mono">{{ '{' + '{name}' + '}' }}</span> where the model fills a value in (path or query — the host is fixed). A name that isn't a parameter is a secret, read at each call.
        </p>
        <CustomToolKeyValueRows
          v-model="query"
          legend="Query parameters"
          noun="query parameter"
          name-placeholder="name"
          :params="paramNames"
          :secrets="secrets"
          :max="30"
        />
        <CustomToolKeyValueRows
          v-model="headers"
          legend="Headers"
          noun="header"
          name-placeholder="X-Header"
          :params="paramNames"
          :secrets="secrets"
          :problem="headerProblem"
          :max="30"
        />
        <UFormField
          v-if="hasBody(method)"
          label="Body (JSON)"
          :error="body.problem ?? undefined"
          help="A value that is only {{name}} keeps its type: a number stays a number. An optional parameter left out drops its key."
        >
          <UTextarea
            v-model="bodyText"
            :rows="6"
            placeholder="{&quot;title&quot;: &quot;{{title}}&quot;, &quot;count&quot;: &quot;{{count}}&quot;}"
            class="w-full font-mono"
          />
        </UFormField>
      </section>

      <!-- Parameters -->
      <section
        class="rounded-2xl border border-default p-4 sm:p-5 space-y-3"
        aria-labelledby="ct-params"
      >
        <h2
          id="ct-params"
          class="text-base font-semibold"
        >
          Parameters
        </h2>
        <p class="text-xs text-toned">
          What the model gives it. Each is checked before anything is sent.
        </p>
        <CustomToolParamRows v-model="params" />
      </section>

      <!-- Sign-in and behaviour -->
      <section
        class="rounded-2xl border border-default p-4 sm:p-5 space-y-4"
        aria-labelledby="ct-auth"
      >
        <h2
          id="ct-auth"
          class="text-base font-semibold"
        >
          Sign-in and behaviour
        </h2>
        <McpServerAuthFields
          v-model="auth"
          :oauth="false"
          :scope="scope"
          :saved="!!t?.has_auth && auth.type === (t?.auth_type ?? 'none')"
        />
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <UFormField
            label="Wait for an answer"
            help="Longest it may take."
          >
            <USelect
              v-model="timeout"
              :items="TIMEOUTS"
              class="w-full"
            />
          </UFormField>
          <UFormField
            label="Ask before running"
            :help="askBefore ? 'Agents that get it ask someone first.' : 'Agents run it without asking.'"
          >
            <USwitch
              v-model="askBefore"
              :label="askBefore ? 'Asks first' : 'Runs without asking'"
              @update:model-value="askTouched = true"
            />
          </UFormField>
        </div>
        <UFormField
          v-if="!editing && org && isManager"
          label="Whose"
        >
          <URadioGroup
            v-model="whose"
            :items="[{ label: 'Yours', value: 'mine', description: 'Your agents use it.' }, { label: org.name, value: 'org', description: 'The organization\'s agents use it; its owner and admins manage it.' }]"
          />
        </UFormField>
      </section>

      <div class="flex flex-wrap items-center justify-end gap-3">
        <span
          v-if="!canSave"
          class="text-sm text-toned"
        >{{ basicsProblem ?? blocking[0]?.label ?? 'Fix the highlighted rows' }}</span>
        <UButton
          :label="editing ? 'Save changes' : 'Add tool'"
          :icon="editing ? 'i-lucide-save' : 'i-lucide-plus'"
          :loading="create.isPending.value || update.isPending.value"
          :disabled="!canSave"
          @click="save"
        />
      </div>
    </div>

    <!-- Checks and Try it -->
    <aside class="space-y-4 lg:sticky lg:top-4">
      <section
        class="rounded-2xl border border-default p-4 space-y-2"
        aria-labelledby="ct-checks"
        data-testid="tool-checks"
      >
        <h2
          id="ct-checks"
          class="text-sm font-semibold"
        >
          Checks
        </h2>
        <p class="text-xs flex items-center gap-2">
          <UBadge
            :color="MCP_RISK[riskOf(method)].color"
            variant="outline"
            size="md"
          >
            {{ MCP_RISK[riskOf(method)].label }}
          </UBadge>
          <span class="text-toned">Acts outside: it calls another service.</span>
        </p>
        <ul class="space-y-1.5">
          <li
            v-for="c in checks"
            :key="c.label"
            class="flex items-start gap-2 text-xs"
          >
            <UIcon
              :name="c.ok ? 'i-lucide-circle-check' : ICON[c.level]"
              class="size-4 shrink-0 mt-px"
              :class="c.ok ? 'text-success-700 dark:text-success-300' : c.level === 'block' ? 'text-error-700 dark:text-error-300' : 'text-warning-700 dark:text-warning-300'"
            />
            <span class="flex-1 min-w-0 wrap-break-word">
              {{ c.label }}
              <UButton
                v-if="c.add"
                size="xs"
                variant="link"
                class="px-1"
                :label="`Add as parameter${c.add.length > 1 ? 's' : ''}`"
                @click="addAsParams(c.add)"
              />
            </span>
          </li>
        </ul>
      </section>
      <section
        class="rounded-2xl border border-default p-4 space-y-3"
        aria-labelledby="ct-try"
      >
        <h2
          id="ct-try"
          class="text-sm font-semibold"
        >
          Try it
        </h2>
        <p class="text-xs text-toned">
          Sends a real request{{ editing ? ' with your changes' : '' }}, nothing is saved. Secrets and credentials are masked in what comes back.
        </p>
        <CustomToolRunner
          :params="params"
          :initial="lastArgs"
          :loading="tryIt.isPending.value"
          :disabled="!!blocking.length || rowProblems"
          :result="tryResult"
          @run="run"
        />
      </section>
    </aside>
  </div>
</template>
