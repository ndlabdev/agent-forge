<script setup lang="ts">
import type { KBSearchResult } from '~/types/knowledge-base'
import { useKBSearchMutation } from '~/queries/useKnowledgeBases'
import { matchWords } from '~/utils/kb'

/** Try a search (docs/KNOWLEDGE_BASES_UI_PLAN.md Q3, §3.3): the passages an
 * agent asking this would get, and those the cutoff left out — retrieval
 * only, no answer is written. */
const props = defineProps<{
  kbId: string
  /** Agents (you may use) that read this KB: where to keep checking it in Evals. */
  agents?: { id: string, name: string }[]
}>()
const emit = defineEmits<{ view: [docId: string, index: number] }>()

const toast = useToast()
const search = useKBSearchMutation(() => props.kbId)
const query = ref('')
const topK = ref(5)
const result = ref<KBSearchResult | null>(null)
const TOP = [3, 5, 10].map(n => ({ label: `Up to ${n} passages`, value: n }))

async function run() {
  const q = query.value.trim()
  if (!q) return
  try {
    result.value = (await search.mutateAsync({ query: q, top_k: topK.value })).data
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t search it', description: getErrorMessage(err, ''), color: 'error' })
  }
}
</script>

<template>
  <div class="space-y-4 max-w-3xl">
    <p class="text-sm text-toned">
      Ask what a user would ask. You see the passages an agent would get — searched by meaning and by exact words, reranked, and only those that match well enough. No answer is written.
    </p>
    <form
      class="flex flex-col sm:flex-row gap-2"
      @submit.prevent="run"
    >
      <UInput
        v-model="query"
        icon="i-lucide-search"
        placeholder="e.g. How long do refunds take?"
        aria-label="Question"
        maxlength="500"
        class="flex-1"
      />
      <USelect
        v-model="topK"
        :items="TOP"
        aria-label="How many passages"
        class="sm:w-48"
      />
      <UButton
        type="submit"
        label="Search"
        icon="i-lucide-search"
        :loading="search.isPending.value"
        :disabled="!query.trim()"
      />
    </form>

    <section
      v-if="result"
      class="space-y-4"
      aria-live="polite"
      data-testid="kb-search-result"
    >
      <p class="text-xs text-toned">
        {{ result.candidates }} passage{{ result.candidates === 1 ? '' : 's' }} looked at<template v-if="result.rerank === 'ok'">
          · reranked
        </template><template v-else-if="result.rerank === 'fallback' || result.rerank === 'disabled'">
          · not reranked (by distance)
        </template><template v-if="result.latency_ms != null">
          · {{ result.latency_ms }} ms
        </template>
      </p>

      <UAlert
        v-if="!result.results.length"
        color="neutral"
        variant="subtle"
        icon="i-lucide-search-x"
        title="Nothing matched well enough"
        description="An agent asked this would answer without this knowledge base."
      />
      <ol
        v-else
        class="space-y-3"
        aria-label="Passages an agent would get"
      >
        <li
          v-for="(h, i) in result.results"
          :key="`${h.doc_id}-${h.index}`"
          class="rounded-xl border border-default p-3 space-y-2"
        >
          <div class="flex flex-wrap items-center gap-x-3 gap-y-1">
            <span class="text-xs font-semibold tabular-nums">{{ i + 1 }}.</span>
            <UButton
              variant="link"
              size="xs"
              class="p-0 font-medium"
              :label="`${h.filename} · passage ${h.index + 1}`"
              @click="emit('view', h.doc_id, h.index)"
            />
            <span class="text-xs text-toned">{{ matchWords(h) }}</span>
          </div>
          <p class="text-sm whitespace-pre-wrap wrap-break-word line-clamp-6">
            {{ h.content }}
          </p>
        </li>
      </ol>

      <details
        v-if="result.left_out.length"
        class="rounded-xl border border-default"
      >
        <summary class="cursor-pointer px-3 py-2 text-sm">
          Left out — {{ result.left_out.length }} passage{{ result.left_out.length === 1 ? '' : 's' }} that didn't match well enough
        </summary>
        <ul class="divide-y divide-default border-t border-default">
          <li
            v-for="h in result.left_out"
            :key="`${h.doc_id}-${h.index}`"
            class="px-3 py-2 space-y-1"
          >
            <p class="text-xs text-toned">
              {{ h.filename }} · passage {{ h.index + 1 }} · {{ matchWords(h) }}
            </p>
            <p class="text-sm text-toned line-clamp-2 wrap-break-word">
              {{ h.content }}
            </p>
          </li>
        </ul>
      </details>

      <p
        v-if="result.results.length && agents?.length"
        class="text-xs text-toned"
      >
        To keep checking it, add this question to an agent's Evals with a "Retrieves source" check:
        <template
          v-for="(a, i) in agents.slice(0, 3)"
          :key="a.id"
        >
          <NuxtLink
            :to="`/agents/${a.id}#evals`"
            class="underline underline-offset-2"
          >{{ a.name }}</NuxtLink>{{ i < Math.min(agents.length, 3) - 1 ? ', ' : '.' }}
        </template>
      </p>
    </section>
  </div>
</template>
