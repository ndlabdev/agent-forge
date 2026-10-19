<script setup lang="ts">
import { BRAND } from '~/utils/brand'

// The public pages (landing, legal): their own header and footer, no app
// sidebar, indexable (docs/LANDING_PLAN.md §2.5).
useHead({ meta: [{ name: 'robots', content: 'index, follow', key: 'robots' }] })

const nav = [
  { label: 'Features', to: '/#features' },
  { label: 'How it works', to: '/#how-it-works' },
  { label: 'Pricing', to: '/#pricing' }
]
const menuOpen = ref(false)
const route = useRoute()
watch(() => route.fullPath, () => {
  menuOpen.value = false
})
</script>

<template>
  <div class="min-h-dvh flex flex-col bg-default text-default">
    <a
      href="#main"
      class="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-primary focus:px-3 focus:py-2 focus:text-white"
    >Skip to content</a>

    <header class="sticky top-0 z-40 border-b border-default/60 bg-default/80 backdrop-blur supports-[backdrop-filter]:bg-default/70">
      <div class="mx-auto flex h-16 max-w-6xl items-center gap-6 px-4 sm:px-6">
        <NuxtLink
          to="/"
          aria-label="Home"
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
        <div class="ml-auto flex items-center gap-2">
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
          class="block py-3 text-base"
        >
          {{ item.label }}
        </NuxtLink>
        <NuxtLink
          to="/login"
          class="block py-3 text-base"
        >
          Sign in
        </NuxtLink>
      </nav>
    </header>

    <main
      id="main"
      class="flex-1"
    >
      <slot />
    </main>

    <footer class="border-t border-default">
      <div class="mx-auto flex max-w-6xl flex-col gap-4 px-4 py-10 sm:flex-row sm:items-center sm:justify-between sm:px-6 text-sm text-muted">
        <AppLogo size="sm" />
        <nav
          aria-label="Footer"
          class="flex flex-wrap gap-x-6 gap-y-2"
        >
          <NuxtLink to="/#pricing">
            Pricing
          </NuxtLink>
          <NuxtLink to="/privacy">
            Privacy
          </NuxtLink>
          <NuxtLink to="/terms">
            Terms
          </NuxtLink>
          <NuxtLink to="/login">
            Sign in
          </NuxtLink>
        </nav>
        <p>© {{ new Date().getFullYear() }} {{ BRAND }}</p>
      </div>
    </footer>
  </div>
</template>
