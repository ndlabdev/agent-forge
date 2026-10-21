<script setup lang="ts">
import type { GalleryCard } from '~/types/gallery'

const props = defineProps<{ listing: GalleryCard }>()

const shownTools = computed(() => props.listing.tools.slice(0, 3))
const moreTools = computed(() => props.listing.tools.length - shownTools.value.length)
</script>

<template>
  <NuxtLink
    :to="`/gallery/${listing.slug}`"
    class="primary-aa group flex flex-col rounded-2xl border border-default bg-default p-4 transition hover:border-primary/60 hover:shadow-md focus-visible:outline-2 focus-visible:outline-primary"
  >
    <div class="flex items-start gap-3">
      <div class="flex size-10 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
        <UIcon
          :name="listing.icon"
          class="size-5"
        />
      </div>
      <div class="min-w-0 flex-1">
        <h3 class="truncate text-sm font-semibold text-highlighted group-hover:text-primary">
          {{ listing.name }}
        </h3>
        <div class="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-toned">
          <span
            v-if="listing.official"
            class="inline-flex items-center gap-1 font-medium text-primary"
          >
            <UIcon
              name="i-lucide-badge-check"
              class="size-3.5"
            />
            Official
          </span>
          <span v-else>By {{ listing.publisher }}</span>
          <span aria-hidden="true">·</span>
          <span>{{ KIND_LABEL[listing.kind] }}</span>
          <UBadge
            v-if="listing.needs_plan"
            color="warning"
            variant="subtle"
            size="sm"
            class="capitalize"
          >
            {{ listing.needs_plan }}
          </UBadge>
        </div>
      </div>
    </div>

    <p class="mt-3 line-clamp-3 flex-1 text-sm text-toned">
      {{ listing.summary }}
    </p>

    <div
      v-if="listing.tools.length"
      class="mt-3 flex flex-wrap gap-1.5"
    >
      <span
        v-for="tool in shownTools"
        :key="tool"
        class="rounded-md bg-elevated px-1.5 py-0.5 text-xs text-toned"
      >{{ toolLabel(tool) }}</span>
      <span
        v-if="moreTools > 0"
        class="rounded-md bg-elevated px-1.5 py-0.5 text-xs text-toned"
      >+{{ moreTools }}</span>
    </div>

    <div class="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-default pt-3 text-xs text-toned">
      <span
        v-if="listing.asks_before.length"
        class="inline-flex items-center gap-1"
      >
        <UIcon
          name="i-lucide-shield-check"
          class="size-3.5 text-success"
        />
        Asks before {{ listing.asks_before.map(toolLabel).join(', ') }}
      </span>
      <span
        v-if="listing.kind === 'prompt'"
        class="inline-flex items-center gap-1"
      >
        <UIcon
          name="i-lucide-library"
          class="size-3.5"
        />
        Goes into your Prompt Library
      </span>
      <span
        v-if="listing.tests"
        class="inline-flex items-center gap-1"
      >
        <UIcon
          name="i-lucide-flask-conical"
          class="size-3.5"
        />
        <template v-if="listing.tested">Tests passed {{ listing.tested.passed }}/{{ listing.tested.total }}</template>
        <template v-else>{{ listing.tests }} test{{ listing.tests === 1 ? '' : 's' }}</template>
      </span>
      <span
        v-if="listing.rating"
        class="inline-flex items-center gap-1"
        :aria-label="`Rated ${listing.rating.average} out of 5 by ${listing.rating.count}`"
      >
        <UIcon
          name="i-lucide-star"
          class="size-3.5 text-warning"
        />
        {{ listing.rating.average.toFixed(1) }} ({{ listing.rating.count }})
      </span>
      <span
        v-if="listing.used_by > 0"
        class="inline-flex items-center gap-1"
      >
        <UIcon
          name="i-lucide-users"
          class="size-3.5"
        />
        Used by {{ listing.used_by }}
      </span>
    </div>
  </NuxtLink>
</template>
