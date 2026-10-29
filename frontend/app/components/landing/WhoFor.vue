<script setup lang="ts">
import { AUDIENCES } from '~/utils/landing'
import { publicListing } from '~/utils/galleryPublic'

// Who it's for: the work a team repeats, as tabs; each shows official Gallery
// templates (their own summary, tools and what they ask before) and where the
// agent asks you. Every panel is in the page for search engines; only the
// chosen one shows.
const GROUPS = AUDIENCES.map(group => ({
  ...group,
  listings: group.slugs.map(slug => publicListing(slug)!).filter(Boolean)
}))

const active = ref(0)
const tabs = useTemplateRef<HTMLButtonElement[]>('tabs')

function onKey(event: KeyboardEvent, i: number) {
  const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key]
  let next: number | undefined
  if (step) next = (i + step + GROUPS.length) % GROUPS.length
  else if (event.key === 'Home') next = 0
  else if (event.key === 'End') next = GROUPS.length - 1
  if (next === undefined) return
  event.preventDefault()
  active.value = next
  tabs.value?.[next]?.focus()
}
</script>

<template>
  <section
    id="use-cases"
    aria-labelledby="who-title"
    class="scroll-mt-20 mx-auto max-w-6xl px-4 py-20 sm:px-6 sm:py-28"
  >
    <div class="flex flex-wrap items-end justify-between gap-6">
      <LandingSectionHeading
        id="who-title"
        eyebrow="Who it’s for"
        title="Small teams with more work than hands"
        lead="Pick the work you repeat. Each agent here is a template, written by us to one standard — install it, give it your context, make it yours."
      />
      <UButton
        to="/templates"
        label="See all templates"
        color="neutral"
        variant="outline"
        trailing-icon="i-lucide-arrow-right"
      />
    </div>

    <div
      role="tablist"
      aria-label="Kinds of work"
      class="mt-10 flex gap-2 overflow-x-auto pb-1"
    >
      <button
        v-for="(group, i) in GROUPS"
        :id="`who-tab-${group.id}`"
        ref="tabs"
        :key="group.id"
        type="button"
        role="tab"
        :aria-selected="active === i"
        :aria-controls="`who-panel-${group.id}`"
        :tabindex="active === i ? 0 : -1"
        class="shrink-0 rounded-full border px-4 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
        :class="active === i
          ? 'border-transparent bg-(--ui-color-primary-600) text-white'
          : 'border-default bg-default text-toned hover:border-primary/40'"
        @click="active = i"
        @keydown="onKey($event, i)"
      >
        {{ group.label }}
      </button>
    </div>

    <div
      v-for="(group, i) in GROUPS"
      v-show="active === i"
      :id="`who-panel-${group.id}`"
      :key="group.id"
      role="tabpanel"
      :aria-labelledby="`who-tab-${group.id}`"
      class="mt-8"
    >
      <h3 class="text-xl font-semibold text-balance">
        {{ group.title }}
      </h3>
      <ul class="mt-6 grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        <li
          v-for="item in group.listings"
          :key="item.slug"
          class="relative flex flex-col rounded-2xl border border-default bg-default p-6 transition hover:border-primary/60"
        >
          <div class="flex items-center gap-3">
            <div class="flex size-10 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
              <UIcon
                :name="item.icon"
                class="size-5"
                aria-hidden="true"
              />
            </div>
            <h4 class="font-semibold">
              <NuxtLink
                :to="`/templates/${item.slug}`"
                class="after:absolute after:inset-0 after:rounded-2xl focus-visible:outline-none focus-visible:after:outline-2 focus-visible:after:outline-primary"
              >{{ item.name }}</NuxtLink>
            </h4>
          </div>
          <p class="mt-3 flex-1 text-sm text-muted text-pretty">
            {{ item.summary }}
          </p>
          <p
            v-if="item.asks_before.length"
            class="mt-4 flex items-center gap-1.5 text-xs text-amber-800 dark:text-amber-300"
          >
            <UIcon
              name="i-lucide-hand"
              class="size-3.5 shrink-0"
              aria-hidden="true"
            />
            Asks before <code
              v-for="(tool, j) in item.asks_before"
              :key="tool"
            >{{ tool }}{{ j < item.asks_before.length - 1 ? ',' : '' }}</code>
          </p>
          <p
            v-else-if="!item.tools.length"
            class="mt-4 text-xs text-toned"
          >
            Writes only — nothing leaves without you
          </p>
        </li>
      </ul>
      <p class="mt-6 flex items-start gap-2 text-sm text-toned">
        <UIcon
          name="i-lucide-shield-check"
          class="mt-0.5 size-4 shrink-0 text-primary"
          aria-hidden="true"
        />
        {{ group.asks }}
      </p>
    </div>
  </section>
</template>
