<script setup lang="ts">
import type { KBOut } from '~/types/knowledge-base'
import { kbCounts, usedBy } from '~/utils/kb'

/** A knowledge base in the list (docs/KNOWLEDGE_BASES_UI_PLAN.md §3.1): whose,
 * how many documents are ready (and what isn't), who uses it, and the next
 * thing to do when something is off. */
const props = defineProps<{ kb: KBOut, orgName?: string | null }>()

const failed = computed(() => props.kb.documents_failed ?? 0)
const empty = computed(() => !props.kb.total_documents && !props.kb.documents_processing && !failed.value)
</script>

<template>
  <article
    class="relative flex flex-col rounded-2xl border border-default bg-default transition-colors hover:border-accented focus-within:ring-2 focus-within:ring-primary"
    data-testid="kb-card"
  >
    <div class="p-4 space-y-2 flex-1">
      <div class="flex items-start justify-between gap-3">
        <h3 class="text-sm font-semibold min-w-0">
          <NuxtLink
            :to="`/knowledge-bases/${kb.id}`"
            class="truncate block after:absolute after:inset-0 after:rounded-2xl focus:outline-none"
          >
            {{ kb.name }}
          </NuxtLink>
        </h3>
        <UBadge
          v-if="failed"
          color="error"
          variant="outline"
          size="md"
          icon="i-lucide-circle-alert"
          class="shrink-0"
        >
          {{ failed }} failed
        </UBadge>
      </div>
      <p
        v-if="kb.description"
        class="text-sm text-toned line-clamp-2 wrap-break-word"
      >
        {{ kb.description }}
      </p>
      <p class="text-xs text-toned">
        {{ kb.org_id ? (orgName ?? 'Organization') : 'Yours' }}<template v-if="kb.can_manage === false">
          · view only
        </template> · {{ kbCounts(kb) }}
      </p>
      <!-- Above the card's link (relative z-10): its own action. -->
      <UButton
        v-if="failed && kb.can_manage !== false"
        :to="`/knowledge-bases/${kb.id}?status=error`"
        size="xs"
        color="neutral"
        variant="outline"
        trailing-icon="i-lucide-arrow-right"
        class="relative z-10"
        :label="`Fix ${failed} document${failed === 1 ? '' : 's'}`"
      />
      <UButton
        v-else-if="empty && kb.can_manage !== false"
        :to="`/knowledge-bases/${kb.id}`"
        size="xs"
        color="neutral"
        variant="soft"
        icon="i-lucide-upload"
        class="relative z-10"
        label="Add documents"
      />
    </div>
    <div class="flex items-center gap-3 px-4 py-2.5 border-t border-default text-xs text-toned">
      <span class="truncate">{{ usedBy(kb.used_by) }}</span>
      <span class="ml-auto shrink-0">{{ formatFileSize(kb.total_size_bytes) }} · changed {{ formatTimeAgo(kb.updated_at) }}</span>
    </div>
  </article>
</template>
