<script setup lang="ts">
import type { ApiGroup, GuideId } from '~/utils/openapi'
import { GUIDES } from '~/utils/openapi'

/** The docs' table of contents: search, the guides, the reference by group
 * (each with its count; the open one lists its endpoints). */
const props = defineProps<{ groups: ApiGroup[], guide?: GuideId, op?: string }>()
const emit = defineEmits<{ guide: [GuideId], op: [string], download: [] }>()

const q = ref('')
const total = computed(() => props.groups.reduce((n, g) => n + g.ops.length, 0))
const openGroup = computed(() => props.groups.find(g => g.ops.some(o => o.slug === props.op))?.label)
const expanded = ref<string | undefined>()
watch(openGroup, g => (expanded.value = g), { immediate: true })
const hits = computed(() => {
  const words = q.value.trim().toLowerCase().split(/\s+/).filter(Boolean)
  if (!words.length) return []
  return props.groups.flatMap(g => g.ops.map(o => ({ g, o })))
    .filter(({ g, o }) => words.every(w => `${o.title} ${o.method} ${o.path} ${o.scopes.join(' ')} ${g.label}`.toLowerCase().includes(w)))
    .slice(0, 30)
})
</script>

<template>
  <nav
    aria-label="Developer docs"
    class="space-y-5 text-sm"
    data-testid="developer-nav"
  >
    <UInput
      v-model="q"
      icon="i-lucide-search"
      :placeholder="`Search ${total} endpoints`"
      aria-label="Search endpoints"
      class="w-full"
    />

    <ul
      v-if="q.trim()"
      class="space-y-0.5"
      aria-label="Search results"
    >
      <li v-if="!hits.length">
        <p class="px-2 py-1.5 text-toned">
          Nothing matches "{{ q.trim() }}".
        </p>
      </li>
      <li
        v-for="h in hits"
        :key="h.o.slug"
      >
        <button
          type="button"
          class="w-full rounded-md px-2 py-1.5 text-start hover:bg-elevated"
          @click="emit('op', h.o.slug); q = ''"
        >
          <span class="block">{{ h.o.title }}</span>
          <span class="block font-mono text-xs text-toned break-all">{{ h.o.method }} {{ h.o.path }}</span>
        </button>
      </li>
    </ul>

    <template v-else>
      <div class="space-y-0.5">
        <p class="px-2 pb-1 text-xs font-semibold uppercase tracking-wide text-toned">
          Get started
        </p>
        <button
          v-for="g in GUIDES"
          :key="g.id"
          type="button"
          class="w-full flex items-center gap-2 rounded-md px-2 py-1.5 text-start"
          :class="guide === g.id ? 'bg-elevated font-semibold text-highlighted' : 'hover:bg-elevated/60'"
          :aria-current="guide === g.id ? 'page' : undefined"
          @click="emit('guide', g.id)"
        >
          <UIcon
            :name="g.icon"
            class="size-4 shrink-0 text-toned"
          />
          {{ g.label }}
        </button>
      </div>

      <div class="space-y-0.5">
        <p class="px-2 pb-1 text-xs font-semibold uppercase tracking-wide text-toned">
          Reference
        </p>
        <div
          v-for="g in groups"
          :key="g.label"
        >
          <button
            type="button"
            class="w-full flex items-center justify-between rounded-md px-2 py-1.5 text-start hover:bg-elevated/60"
            :class="openGroup === g.label ? 'font-semibold text-highlighted' : ''"
            :aria-expanded="expanded === g.label"
            @click="expanded = expanded === g.label ? undefined : g.label"
          >
            {{ g.label }}
            <span class="tabular-nums text-toned">{{ g.ops.length }}</span>
          </button>
          <ul
            v-if="expanded === g.label"
            class="ms-2 border-s border-default ps-2 space-y-0.5"
          >
            <li
              v-for="o in g.ops"
              :key="o.slug"
            >
              <button
                type="button"
                class="w-full rounded-md px-2 py-1 text-start"
                :class="op === o.slug ? 'bg-elevated font-semibold text-highlighted' : 'text-toned hover:bg-elevated/60 hover:text-default'"
                :aria-current="op === o.slug ? 'page' : undefined"
                @click="emit('op', o.slug)"
              >
                {{ o.title }}
              </button>
            </li>
          </ul>
        </div>
      </div>

      <UButton
        icon="i-lucide-download"
        color="neutral"
        variant="link"
        size="sm"
        label="Download the OpenAPI spec"
        class="px-2"
        @click="emit('download')"
      />
    </template>
  </nav>
</template>
