<script setup lang="ts">
import type { McpFlag } from '~/types/mcp-server'
import { flagDetail, MCP_FLAG } from '~/utils/mcp'

/** Warnings about a tool's description (backend tools/mcp/trust.flags). */
defineProps<{ flags: McpFlag[] }>()
</script>

<template>
  <ul
    v-if="flags.length"
    class="space-y-0.5"
    data-testid="mcp-tool-flags"
  >
    <li
      v-for="f in flags"
      :key="f.code"
      class="text-xs text-warning-700 dark:text-warning-300 flex items-start gap-1"
    >
      <UIcon
        name="i-lucide-triangle-alert"
        class="size-3.5 mt-0.5 shrink-0"
      />
      <span class="wrap-break-word min-w-0">{{ MCP_FLAG[f.code] ?? f.code }}<template v-if="flagDetail(f)">: {{ flagDetail(f) }}</template></span>
    </li>
  </ul>
</template>
