<script setup lang="ts">
import type { RunAttachment } from '~/types/run'

const props = defineProps<{
  runId: string
  files: RunAttachment[]
}>()

const config = useRuntimeConfig()
const { ensureToken } = useApi()

async function downloadFile(att: RunAttachment) {
  const token = await ensureToken()
  const url = `${config.public.apiBase}/files/${props.runId}/${att.id}_${att.filename}`
  const res = await fetch(url, { headers: { Authorization: `Bearer ${token}` } })
  const blob = await res.blob()
  const blobUrl = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = blobUrl
  a.download = att.filename
  a.click()
  setTimeout(() => URL.revokeObjectURL(blobUrl), 1000)
}
</script>

<template>
  <div class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 overflow-hidden">
    <div class="flex items-center gap-2 px-5 py-3 border-b border-gray-100 dark:border-gray-800 bg-gray-50 dark:bg-gray-800/50">
      <UIcon
        name="i-lucide-paperclip"
        class="w-4 h-4 text-blue-600 dark:text-blue-400"
      />
      <h3 class="text-sm font-semibold">
        Generated Files
      </h3>
      <span class="text-xs text-muted ml-auto">
        {{ files.length }} {{ files.length === 1 ? 'file' : 'files' }}
      </span>
    </div>
    <div class="p-4 space-y-2">
      <button
        v-for="att in files"
        :key="att.id"
        class="flex items-center gap-3 w-full rounded-lg border border-gray-200 dark:border-gray-700 px-4 py-3 text-left hover:bg-gray-50 dark:hover:bg-gray-800 transition-colors cursor-pointer"
        @click="downloadFile(att)"
      >
        <div class="flex items-center justify-center w-9 h-9 rounded-lg bg-blue-50 dark:bg-blue-950 shrink-0">
          <UIcon
            name="i-lucide-file-down"
            class="w-4.5 h-4.5 text-blue-600 dark:text-blue-400"
          />
        </div>
        <div class="flex-1 min-w-0">
          <p class="text-sm font-medium truncate">
            {{ att.filename }}
          </p>
          <p class="text-xs text-muted">
            {{ att.content_type }} · {{ formatFileSize(att.size) }}
          </p>
        </div>
        <UIcon
          name="i-lucide-download"
          class="w-4 h-4 text-muted shrink-0"
        />
      </button>
    </div>
  </div>
</template>
