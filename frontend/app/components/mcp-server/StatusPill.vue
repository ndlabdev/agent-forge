<script setup lang="ts">
import type { McpServerStatus } from '~/types/mcp-server'
import { MCP_STATUS } from '~/utils/mcp'

/** A server's state: a dot and its word (never the color alone). */
defineProps<{ status: McpServerStatus }>()
</script>

<template>
  <span
    class="inline-flex items-center gap-1.5 text-xs font-medium"
    data-testid="mcp-status"
  >
    <span
      class="size-2 rounded-full shrink-0"
      :class="MCP_STATUS[status].dot"
      aria-hidden="true"
    />
    {{ MCP_STATUS[status].label }}
  </span>
</template>
