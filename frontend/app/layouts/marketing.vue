<script setup lang="ts">
import { BRAND } from '~/utils/brand'

// The public pages (landing, legal): their own header and footer, no app
// sidebar, indexable (docs/LANDING_PLAN.md §2.5, S1, S14).
useHead({ meta: [{ name: 'robots', content: 'index, follow', key: 'robots' }] })

const nav = [
  { label: 'Features', to: '/#features' },
  { label: 'How it works', to: '/#how-it-works' },
  { label: 'Templates', to: '/#use-cases' },
  { label: 'Pricing', to: '/pricing' }
]

const footer = [
  {
    title: 'Product',
    links: [
      { label: 'Features', to: '/#features' },
      { label: 'How it works', to: '/#how-it-works' },
      { label: 'Templates', to: '/#use-cases' },
      { label: 'Pricing', to: '/pricing' }
    ]
  },
  {
    title: 'Account',
    links: [
      { label: 'Start free', to: '/register' },
      { label: 'Sign in', to: '/login' }
    ]
  },
  {
    title: 'Legal',
    links: [
      { label: 'Privacy', to: '/privacy' },
      { label: 'Terms', to: '/terms' }
    ]
  }
]

const { enabled: analyticsEnabled, reopen: openCookieSettings } = useConsent()

const menuOpen = ref(false)
const route = useRoute()
watch(() => route.fullPath, () => {
  menuOpen.value = false
})

// The header is see-through over the hero and gets its background once the page scrolls.
const scrolled = ref(false)
function onScroll() {
  scrolled.value = window.scrollY > 8
}
onMounted(() => {
  onScroll()
  window.addEventListener('scroll', onScroll, { passive: true })
})
onBeforeUnmount(() => window.removeEventListener('scroll', onScroll))
</script>

<template>
  <div class="marketing min-h-dvh flex flex-col bg-default text-default">
    <a
      href="#main"
      class="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-(--ui-color-primary-600) focus:px-3 focus:py-2 focus:text-white"
    >Skip to content</a>

    <header
      class="sticky top-0 z-40 transition-colors duration-200"
      :class="scrolled || menuOpen ? 'border-b border-default bg-default/85 backdrop-blur supports-backdrop-filter:bg-default/70' : 'border-b border-transparent'"
    >
      <div class="mx-auto flex h-16 max-w-6xl items-center gap-6 px-4 sm:px-6">
        <NuxtLink
          to="/"
          :aria-label="`${BRAND} home`"
        >
          <AppLogo />
        </NuxtLink>
        <nav
          aria-label="Main"
          class="hidden md:flex items-center gap-6 text-sm text-muted"
        >
          <NuxtLink
            v-for="item in nav"
            :key="item.to"
            :to="item.to"
            class="hover:text-default transition-colors"
          >
            {{ item.label }}
          </NuxtLink>
        </nav>
        <div class="ml-auto flex items-center gap-1 sm:gap-2">
          <UColorModeButton
            color="neutral"
            variant="ghost"
            class="hidden sm:inline-flex"
          />
          <UButton
            to="/login"
            label="Sign in"
            color="neutral"
            variant="ghost"
            class="hidden sm:inline-flex"
          />
          <UButton
            to="/register"
            label="Start free"
          />
          <UButton
            class="md:hidden"
            :icon="menuOpen ? 'i-lucide-x' : 'i-lucide-menu'"
            color="neutral"
            variant="ghost"
            :aria-expanded="menuOpen"
            aria-controls="mobile-menu"
            aria-label="Menu"
            @click="menuOpen = !menuOpen"
          />
        </div>
      </div>
      <nav
        v-if="menuOpen"
        id="mobile-menu"
        aria-label="Mobile"
        class="md:hidden border-t border-default bg-default px-4 pb-4"
      >
        <NuxtLink
          v-for="item in nav"
          :key="item.to"
          :to="item.to"
          class="flex min-h-11 items-center text-base"
        >
          {{ item.label }}
        </NuxtLink>
        <NuxtLink
          to="/login"
          class="flex min-h-11 items-center text-base"
        >
          Sign in
        </NuxtLink>
        <div class="flex min-h-11 items-center justify-between text-base">
          <span>Appearance</span>
          <UColorModeButton
            color="neutral"
            variant="ghost"
          />
        </div>
      </nav>
    </header>

    <main
      id="main"
      class="flex-1"
    >
      <slot />
    </main>

    <footer class="border-t border-default">
      <div class="mx-auto max-w-6xl px-4 py-12 sm:px-6">
        <div class="grid gap-8 md:grid-cols-[1.5fr_repeat(3,1fr)]">
          <div class="space-y-3">
            <AppLogo />
            <p class="max-w-xs text-sm text-muted">
              AI agents you can trust in production — with a person in the loop where it matters.
            </p>
          </div>
          <!-- Columns: side by side from md; folded on a phone -->
          <div
            v-for="col in footer"
            :key="col.title"
          >
            <details class="group md:hidden border-b border-default py-2">
              <summary class="flex min-h-11 cursor-pointer list-none items-center justify-between text-sm font-semibold">
                {{ col.title }}
                <UIcon
                  name="i-lucide-chevron-down"
                  class="size-4 transition-transform group-open:rotate-180"
                />
              </summary>
              <ul class="pb-2">
                <li
                  v-for="link in col.links"
                  :key="link.to"
                >
                  <NuxtLink
                    :to="link.to"
                    class="flex min-h-11 items-center text-sm text-muted hover:text-default"
                  >
                    {{ link.label }}
                  </NuxtLink>
                </li>
              </ul>
            </details>
            <div class="hidden md:block">
              <p class="text-sm font-semibold">
                {{ col.title }}
              </p>
              <ul class="mt-3 space-y-2">
                <li
                  v-for="link in col.links"
                  :key="link.to"
                >
                  <NuxtLink
                    :to="link.to"
                    class="text-sm text-muted hover:text-default"
                  >
                    {{ link.label }}
                  </NuxtLink>
                </li>
              </ul>
            </div>
          </div>
        </div>
        <div class="mt-10 flex flex-wrap items-center gap-x-6 gap-y-2 text-xs text-muted">
          <p>© {{ new Date().getFullYear() }} {{ BRAND }}</p>
          <button
            v-if="analyticsEnabled"
            type="button"
            class="min-h-11 hover:text-default sm:min-h-0"
            @click="openCookieSettings"
          >
            Cookie settings
          </button>
        </div>
      </div>
    </footer>
    <ConsentBanner />
  </div>
</template>

<style>
/* White text on the primary colour must reach WCAG AA (4.5:1) on the public
   pages: one shade darker in light mode (500 → 600). The app keeps its own. */
.marketing {
  --ui-primary: var(--ui-color-primary-600);
}
.dark .marketing {
  --ui-primary: var(--ui-color-primary-400);
}
</style>
