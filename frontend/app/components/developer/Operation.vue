<script setup lang="ts">
import type { ApiOp, Lang } from '~/utils/openapi'
import { codeFor } from '~/utils/openapi'

/** One endpoint of the reference (docs/DEVELOPERS_PLAN.md, direction A): what
 * it does, what it takes, how it fails — and beside it, code that calls it
 * for one of your own agents. */
const props = defineProps<{ op: ApiOp, base: string }>()

const agentId = ref('')
const lang = ref<Lang>('curl')
const LANGS: { label: string, value: Lang }[] = [
  { label: 'cURL', value: 'curl' },
  { label: 'Python', value: 'python' },
  { label: 'JavaScript', value: 'javascript' }
]
const takesAgent = computed(() => props.op.path.includes('{agent_id}'))
const code = computed(() => codeFor(props.op, lang.value, props.base, agentId.value ? { agent_id: agentId.value } : {}))
const codeLang = computed(() => (lang.value === 'curl' ? 'bash' : lang.value))
const pathParams = computed(() => props.op.params.filter(p => p.in === 'path'))
const queryParams = computed(() => props.op.params.filter(p => p.in === 'query'))
const ok = computed(() => props.op.responses.find(r => r.code.startsWith('2')))
const METHOD_TONE: Record<string, string> = {
  GET: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300',
  POST: 'bg-blue-100 text-blue-800 dark:bg-blue-950 dark:text-blue-300',
  PUT: 'bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-300',
  PATCH: 'bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-300',
  DELETE: 'bg-red-100 text-red-800 dark:bg-red-950 dark:text-red-300'
}
</script>

<template>
  <article
    class="grid gap-8 xl:grid-cols-[minmax(0,1fr)_minmax(0,28rem)] items-start"
    data-testid="developer-operation"
  >
    <div class="min-w-0 space-y-6">
      <header class="space-y-3">
        <h1 class="text-2xl font-semibold">
          {{ op.title }}
        </h1>
        <div class="flex flex-wrap items-center gap-2 font-mono text-sm">
          <span
            class="rounded-md px-2 py-0.5 font-semibold"
            :class="METHOD_TONE[op.method]"
          >{{ op.method }}</span>
          <span class="break-all">{{ op.path }}</span>
        </div>
        <p class="flex flex-wrap gap-2 text-sm">
          <template v-if="op.auth === 'key'">
            <UBadge
              v-for="s in op.scopes"
              :key="s"
              color="neutral"
              variant="outline"
              size="md"
            >
              scope · {{ s }}
            </UBadge>
            <UBadge
              v-if="!op.scopes.length"
              color="neutral"
              variant="outline"
              size="md"
            >
              any API key
            </UBadge>
          </template>
          <UBadge
            v-else
            color="neutral"
            variant="outline"
            size="md"
          >
            no key — the URL's token is the secret
          </UBadge>
        </p>
        <p
          v-if="op.description"
          class="text-[15px] leading-relaxed whitespace-pre-line"
        >
          {{ op.description }}
        </p>
      </header>

      <section
        v-if="pathParams.length || queryParams.length"
        aria-labelledby="params"
        class="space-y-2"
      >
        <h2
          id="params"
          class="text-base font-semibold"
        >
          Parameters
        </h2>
        <dl class="divide-y divide-default border-y border-default">
          <div
            v-for="p in [...pathParams, ...queryParams]"
            :key="`${p.in}-${p.name}`"
            class="py-2.5"
          >
            <dt class="flex flex-wrap items-baseline gap-x-2">
              <code class="font-mono text-sm font-semibold">{{ p.name }}</code>
              <span class="text-xs text-toned">{{ p.in }} · {{ p.type }}{{ p.required ? ' · required' : '' }}</span>
            </dt>
            <dd
              v-if="p.description"
              class="mt-0.5 text-sm text-toned"
            >
              {{ p.description }}
            </dd>
          </div>
        </dl>
      </section>

      <section
        v-if="op.body?.fields.length"
        aria-labelledby="body"
        class="space-y-2"
      >
        <h2
          id="body"
          class="text-base font-semibold"
        >
          {{ op.body.type === 'form' ? 'Form fields' : 'Body' }}
        </h2>
        <dl class="divide-y divide-default border-y border-default">
          <div
            v-for="f in op.body.fields"
            :key="f.name"
            class="py-2.5"
          >
            <dt class="flex flex-wrap items-baseline gap-x-2">
              <code class="font-mono text-sm font-semibold">{{ f.name }}</code>
              <span class="text-xs text-toned break-all">{{ f.type }}{{ f.required ? ' · required' : '' }}{{ f.rules ? ` · ${f.rules}` : '' }}</span>
            </dt>
            <dd
              v-if="f.description"
              class="mt-0.5 text-sm text-toned"
            >
              {{ f.description }}
            </dd>
          </div>
        </dl>
      </section>

      <section
        aria-labelledby="fails"
        class="space-y-2"
      >
        <h2
          id="fails"
          class="text-base font-semibold"
        >
          When it fails
        </h2>
        <ul class="text-sm space-y-1 list-disc ps-5">
          <li v-if="op.auth === 'key'">
            <b>401</b> — no key, or one that is revoked or expired
          </li>
          <li v-if="op.scopes.length">
            <b>403</b> INSUFFICIENT_SCOPE — the key needs {{ op.scopes.join(' and ') }}
          </li>
          <li v-if="op.path.includes('{')">
            <b>404</b> — not found, or not something this key reaches (its space, its agents)
          </li>
          <li><b>422</b> — a parameter or field isn't valid; <code>detail</code> says which</li>
          <li v-if="op.auth === 'key'">
            <b>429</b> — over the key's rate limit (300 a minute on Pro, 600 on Business)
          </li>
        </ul>
      </section>
    </div>

    <aside
      class="min-w-0 rounded-xl bg-[#0d1117] p-4 space-y-3 xl:sticky xl:top-4"
      aria-label="Example"
    >
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div
          role="group"
          aria-label="Language"
          class="flex gap-1"
        >
          <UButton
            v-for="l in LANGS"
            :key="l.value"
            size="xs"
            :color="lang === l.value ? 'neutral' : 'neutral'"
            :variant="lang === l.value ? 'solid' : 'ghost'"
            :class="lang === l.value ? '' : 'text-slate-300 hover:text-white'"
            :aria-pressed="lang === l.value"
            :label="l.label"
            @click="lang = l.value"
          />
        </div>
        <DeveloperCopyButton :text="code" />
      </div>
      <AgentSelectMenu
        v-if="takesAgent"
        v-model="agentId"
        placeholder="Fill in one of your agents"
        aria-label="Agent for the example"
        class="w-full"
      />
      <DeveloperCodeBlock
        :code="code"
        :lang="codeLang"
      />
      <template v-if="ok?.example !== undefined">
        <p class="text-xs font-semibold uppercase tracking-wide text-slate-300">
          {{ ok.code }} {{ ok.description }}
        </p>
        <DeveloperCodeBlock
          :code="JSON.stringify(ok.example, null, 2)"
          lang="json"
          class="max-h-96 overflow-y-auto"
        />
      </template>
    </aside>
  </article>
</template>
