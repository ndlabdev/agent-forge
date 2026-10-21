<script setup lang="ts">
import { usePromptUsageQuery, usePromptVersionQuery } from '~/queries/usePromptTemplates'

/** Releasing a version, saying first what changes for whom
 * (docs/PROMPT_LIBRARY_PLAN.md §8.5). */
const props = defineProps<{ templateId: string, name: string, version: number | null, liveVersion: number, loading?: boolean }>()
const emit = defineEmits<{ close: [], confirm: [version: number] }>()

const idRef = toRef(props, 'templateId')
const { data: usageData, isLoading } = usePromptUsageQuery(idRef)
const { data: vData } = usePromptVersionQuery(idRef, toRef(props, 'version'))
const usage = computed(() => usageData.value?.data ?? null)
const following = computed(() => usage.value?.agents.filter(a => !a.pinned_version) ?? [])
const pinned = computed(() => usage.value?.agents.filter(a => a.pinned_version) ?? [])
// Agents you can't see: counted with those that follow live (a release may change them).
const others = computed(() => usage.value?.others ?? 0)
const nobody = computed(() => !following.value.length && !others.value)
const rollback = computed(() => props.version !== null && props.version < props.liveVersion)
const followingSentence = computed(() => {
  const n = following.value.length + others.value
  const names = following.value.slice(0, 5).map(a => a.name).join(', ')
  const more = following.value.length > 5 ? ` and ${following.value.length - 5} more` : ''
  const hidden = others.value ? ` (${others.value} you don't have access to)` : ''
  return `${n} agent${n > 1 ? 's follow' : ' follows'} the live version and use${n > 1 ? '' : 's'} v${props.version} from ${n > 1 ? 'their' : 'its'} next run${names ? `: ${names}${more}` : ''}${hidden}.`
})
</script>

<template>
  <UModal
    :open="version !== null"
    :title="`Release v${version} of “${name}”`"
    :description="rollback ? `Rolls back from v${liveVersion}.` : `It replaces v${liveVersion} as the live version.`"
    @update:open="(o: boolean) => { if (!o) emit('close') }"
  >
    <template #body>
      <div class="primary-aa space-y-4 text-sm">
        <USkeleton
          v-if="isLoading"
          class="h-20 rounded-lg"
        />
        <template v-else>
          <section>
            <h3 class="font-semibold mb-1.5">
              What changes
            </h3>
            <p
              v-if="nobody"
              class="text-toned"
            >
              No agent follows the live version — nothing changes for anyone.
            </p>
            <ul
              v-else
              class="space-y-1.5"
            >
              <li v-if="following.length || others">
                {{ followingSentence }}
              </li>
              <li v-if="pinned.length">
                {{ pinned.length }} agent{{ pinned.length > 1 ? 's are' : ' is' }} pinned to a version and won't change.
              </li>
            </ul>
          </section>
          <section>
            <h3 class="font-semibold mb-1">
              Changes in v{{ version }}
            </h3>
            <p class="text-toned">
              {{ vData?.data?.changelog || 'No note' }} ·
              <NuxtLink
                :to="`/prompt-library/${templateId}/compare?a=${liveVersion}&b=${version}`"
                class="text-primary hover:underline"
              >View the diff</NuxtLink>
            </p>
          </section>
          <p class="text-toned">
            You can release another version at any time, and undo right after.
          </p>
        </template>
      </div>
    </template>
    <template #footer>
      <div class="primary-aa flex w-full justify-end gap-2">
        <UButton
          label="Cancel"
          color="neutral"
          variant="ghost"
          @click="emit('close')"
        />
        <UButton
          :label="`Release v${version}`"
          icon="i-lucide-rocket"
          :loading="loading"
          @click="version !== null && emit('confirm', version)"
        />
      </div>
    </template>
  </UModal>
</template>
