<script setup lang="ts">
import { PUBLIC_LISTINGS, type PublicListing } from '~/utils/galleryPublic'

// Who it's for (v3): the official templates as two strips that drift in
// opposite directions — what people can start from, at a glance. They stop on
// hover or keyboard focus; under reduced motion they don't move and scroll
// sideways instead. Every template is a real link, once (the repeat that closes
// the loop is hidden from assistive tech and the tab order).
const KIND: Record<PublicListing['kind'], string> = { agent: 'Agent', multi_step: 'Steps', prompt: 'Prompt' }
const CATEGORY: Record<string, string> = {
  support: 'Support', sales: 'Sales', content: 'Content', research: 'Research',
  operations: 'Operations', engineering: 'Engineering', data: 'Data'
}

const listings = PUBLIC_LISTINGS.filter(l => l.kind !== 'prompt')
const half = Math.ceil(listings.length / 2)
const rows = [listings.slice(0, half), listings.slice(half)]
</script>

<template>
  <section
    id="use-cases"
    aria-labelledby="who-title"
    class="scroll-mt-20 py-20 sm:py-28"
  >
    <div class="mx-auto flex max-w-6xl flex-wrap items-end justify-between gap-6 px-4 sm:px-6">
      <LandingSectionHeading
        id="who-title"
        eyebrow="Who it’s for"
        title="Small teams with more work than hands"
        lead="Start from the work you repeat. Every agent here is a template written by us to one standard — install it, give it your context, make it yours."
      />
      <UButton
        to="/templates"
        label="See all templates"
        color="neutral"
        variant="outline"
        trailing-icon="i-lucide-arrow-right"
      />
    </div>

    <div class="mt-8 space-y-2">
      <div
        v-for="(row, r) in rows"
        :key="r"
        class="marquee group"
      >
        <ul
          class="marquee-track flex w-max"
          :class="r === 1 && 'marquee-track--reverse'"
          role="list"
        >
          <li
            v-for="(item, copy) in [...row.map(l => ({ l, dup: false })), ...row.map(l => ({ l, dup: true }))]"
            :key="`${item.l.slug}-${copy}`"
            class="mr-4 w-72 shrink-0 sm:w-80"
            :class="item.dup && 'marquee-dup'"
            :aria-hidden="item.dup || undefined"
          >
            <NuxtLink
              :to="`/templates/${item.l.slug}`"
              :tabindex="item.dup ? -1 : undefined"
              class="flex h-full flex-col gap-2 rounded-2xl border border-default bg-default p-4 transition hover:-translate-y-0.5 hover:border-primary/40 hover:shadow-lg hover:shadow-primary/5"
            >
              <span class="flex items-center gap-3">
                <span class="flex size-9 shrink-0 items-center justify-center rounded-xl bg-primary/10">
                  <UIcon
                    :name="item.l.icon"
                    class="size-4.5 text-primary"
                    aria-hidden="true"
                  />
                </span>
                <span class="min-w-0">
                  <span class="block truncate text-sm font-semibold">{{ item.l.name }}</span>
                  <span class="block text-xs text-muted">{{ CATEGORY[item.l.category] ?? item.l.category }} · {{ KIND[item.l.kind] }}<template v-if="item.l.needs_plan"> · Pro</template></span>
                </span>
              </span>
              <span class="line-clamp-2 text-sm leading-6 text-toned">{{ item.l.summary }}</span>
            </NuxtLink>
          </li>
        </ul>
      </div>
    </div>
  </section>
</template>

<style scoped>
.marquee {
  overflow: hidden;
  /* room for a card that lifts on hover — overflow would clip its top border */
  padding-block: 0.5rem;
  -webkit-mask-image: linear-gradient(90deg, transparent, #000 6%, #000 94%, transparent);
  mask-image: linear-gradient(90deg, transparent, #000 6%, #000 94%, transparent);
}
@keyframes marquee { from { transform: translateX(0) } to { transform: translateX(-50%) } }
.marquee-track { animation: marquee 70s linear infinite; }
.marquee-track--reverse { animation-direction: reverse; animation-duration: 80s; }
.marquee:hover .marquee-track,
.marquee:focus-within .marquee-track { animation-play-state: paused; }
@media (prefers-reduced-motion: reduce) {
  .marquee { overflow-x: auto; -webkit-mask-image: none; mask-image: none; }
  .marquee-track { animation: none; padding-left: 1rem; }
  .marquee-dup { display: none; }
}
</style>
