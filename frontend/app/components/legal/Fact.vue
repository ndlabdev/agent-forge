<script setup lang="ts">
import { LEGAL, LEGAL_PLACEHOLDERS, type LegalField } from '~/utils/legal'

// One owner-supplied fact in a legal page (utils/legal), or a highlighted
// placeholder while it is missing.
const props = defineProps<{ field: LegalField }>()
const value = computed(() => LEGAL[props.field].trim())
</script>

<template>
  <a
    v-if="value && field === 'email'"
    :href="`mailto:${value}`"
  >{{ value }}</a>
  <span v-else-if="value">{{ value }}</span>
  <mark
    v-else
    class="rounded bg-amber-100 px-1 text-amber-900 dark:bg-amber-500/20 dark:text-amber-200"
  >[{{ LEGAL_PLACEHOLDERS[field] }}]</mark>
</template>
