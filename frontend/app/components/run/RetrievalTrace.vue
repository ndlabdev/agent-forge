<script setup lang="ts">
import type { RetrievalTrace } from '~/types/run'

defineProps<{ traces: RetrievalTrace[] }>()

const RERANK_LABEL: Record<string, string> = {
  ok: 'reranked',
  fallback: 'rerank failed · distance cutoff',
  gated: 'nothing close to the question · not reranked',
  few: 'few candidates · distance cutoff',
  disabled: 'distance cutoff',
  skipped: 'no candidates'
}
</script>

<template>
  <div class="rounded-lg border border-teal-200 dark:border-teal-900/50 bg-teal-50/50 dark:bg-teal-950/20 p-3">
    <div class="flex items-center gap-1.5 mb-2">
      <UIcon
        name="i-lucide-search"
        class="w-3.5 h-3.5 text-teal-500"
      />
      <span class="text-xs font-semibold text-teal-700 dark:text-teal-400">
        Knowledge Retrieval ({{ traces.length }})
      </span>
    </div>
    <div class="space-y-2">
      <div
        v-for="(t, tIdx) in traces"
        :key="tIdx"
        class="rounded-md bg-white dark:bg-gray-900 p-2 text-xs space-y-1.5"
      >
        <div class="flex flex-wrap items-center gap-x-2 gap-y-0.5">
          <span class="font-medium">{{ t.origin === 'prefetch' ? 'Task' : 'search_knowledge' }}:</span>
          <span class="text-muted truncate max-w-full">“{{ t.query }}”</span>
        </div>
        <p class="text-[10px] text-muted">
          <template v-if="t.candidates != null">
            {{ t.candidates }} candidates ·
          </template>
          <span :class="{ 'text-amber-600 dark:text-amber-400': t.rerank === 'fallback' }">{{ RERANK_LABEL[t.rerank ?? ''] ?? t.rerank }}</span>
          <template v-if="t.latency_ms != null">
            · {{ t.latency_ms }} ms
          </template>
        </p>
        <p
          v-if="!t.results.length"
          class="text-muted italic"
        >
          Nothing relevant enough — no passages used.
        </p>
        <ul
          v-else
          class="space-y-1"
        >
          <li
            v-for="r in t.results"
            :key="r.id"
            class="flex items-center gap-2"
          >
            <span class="font-mono font-semibold text-primary shrink-0">{{ r.id }}</span>
            <span class="truncate flex-1">{{ r.title }}</span>
            <span
              v-if="r.named"
              class="text-[10px] px-1 rounded bg-primary-50 dark:bg-primary-950/50 text-primary shrink-0"
              title="The question names this document, so its passages are always included"
            >named</span>
            <span
              v-if="r.keyword_hit"
              class="text-[10px] px-1 rounded bg-gray-100 dark:bg-gray-800 text-muted shrink-0"
              title="Also matched by keyword search"
            >kw</span>
            <span class="text-[10px] text-muted tabular-nums shrink-0">
              {{ r.relevance != null ? `rel ${r.relevance.toFixed(2)}` : `dist ${r.distance.toFixed(3)}` }}
            </span>
          </li>
        </ul>
      </div>
    </div>
  </div>
</template>
