<script setup lang="ts">
import { toolParams } from '~/utils/mcp'

/** A tool's parameters as a table — or its schema as JSON. */
const props = defineProps<{ schema: Record<string, unknown> | null | undefined }>()

const rows = computed(() => toolParams(props.schema))
const asJson = ref(false)
</script>

<template>
  <div class="space-y-1.5">
    <div class="flex items-center gap-2">
      <span class="text-xs font-medium text-toned">Parameters</span>
      <UButton
        size="xs"
        color="neutral"
        variant="link"
        :label="asJson ? 'Show as a table' : 'Show JSON'"
        class="px-0"
        @click="asJson = !asJson"
      />
    </div>
    <pre
      v-if="asJson"
      class="text-xs text-toned p-2 rounded-md bg-elevated/50 overflow-x-auto max-h-64"
      tabindex="0"
    >{{ JSON.stringify(schema ?? {}, null, 2) }}</pre>
    <p
      v-else-if="!rows.length"
      class="text-xs text-toned"
    >
      None.
    </p>
    <div
      v-else
      class="overflow-x-auto"
    >
      <table class="w-full text-xs">
        <thead class="text-left text-toned">
          <tr>
            <th
              scope="col"
              class="py-1 pr-3 font-medium"
            >
              Name
            </th>
            <th
              scope="col"
              class="py-1 pr-3 font-medium"
            >
              Type
            </th>
            <th
              scope="col"
              class="py-1 font-medium"
            >
              Description
            </th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="p in rows"
            :key="p.name"
            class="border-t border-default align-top"
          >
            <td class="py-1 pr-3 font-mono whitespace-nowrap">
              {{ p.name }}<span
                v-if="p.required"
                class="text-error-700 dark:text-error-300"
                title="Required"
                aria-hidden="true"
              > *</span><span
                v-if="p.required"
                class="sr-only"
              > (required)</span>
            </td>
            <td class="py-1 pr-3 font-mono text-toned whitespace-nowrap">
              {{ p.type }}
            </td>
            <td class="py-1 text-toned wrap-break-word">
              {{ p.description || '—' }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
