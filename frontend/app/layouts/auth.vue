<template>
  <div class="min-h-screen flex">
    <!-- Left: Branding panel -->
    <div class="hidden lg:flex lg:w-1/2 relative bg-primary-600 dark:bg-primary-950 overflow-hidden">
      <!-- Decorative gradient blobs -->
      <div class="absolute inset-0">
        <div class="absolute -top-24 -left-24 w-96 h-96 bg-primary-400/30 dark:bg-primary-400/10 rounded-full blur-3xl" />
        <div class="absolute bottom-0 right-0 w-80 h-80 bg-primary-300/20 dark:bg-primary-300/5 rounded-full blur-3xl" />
        <div class="absolute top-1/2 left-1/3 w-64 h-64 bg-violet-400/20 dark:bg-violet-400/10 rounded-full blur-2xl" />
      </div>

      <!-- Content -->
      <div class="relative z-10 flex flex-col justify-between p-12 text-white">
        <!-- Logo -->
        <div class="flex items-center gap-3">
          <div class="flex items-center justify-center w-10 h-10 rounded-xl bg-white/15 backdrop-blur-sm">
            <UIcon name="i-lucide-bot" class="w-6 h-6" />
          </div>
          <span class="text-xl font-bold tracking-tight">AgentForge</span>
        </div>

        <!-- Hero text -->
        <div class="space-y-6">
          <h2 class="text-4xl font-bold leading-tight">
            Build intelligent<br>AI agents in minutes
          </h2>
          <p class="text-lg text-white/70 max-w-md">
            Design, deploy, and monitor autonomous agents powered by the latest language models.
          </p>

          <!-- Feature list -->
          <div class="space-y-3 pt-2">
            <div class="flex items-center gap-3 text-sm text-white/80">
              <div class="flex items-center justify-center w-7 h-7 rounded-lg bg-white/10">
                <UIcon name="i-lucide-zap" class="w-4 h-4" />
              </div>
              Smart model routing — auto-select the best LLM
            </div>
            <div class="flex items-center gap-3 text-sm text-white/80">
              <div class="flex items-center justify-center w-7 h-7 rounded-lg bg-white/10">
                <UIcon name="i-lucide-wrench" class="w-4 h-4" />
              </div>
              Built-in tools — web search, API calls, email & more
            </div>
            <div class="flex items-center gap-3 text-sm text-white/80">
              <div class="flex items-center justify-center w-7 h-7 rounded-lg bg-white/10">
                <UIcon name="i-lucide-activity" class="w-4 h-4" />
              </div>
              Real-time streaming — watch agents think live
            </div>
          </div>
        </div>

        <!-- Bottom quote -->
        <p class="text-sm text-white/40">
          &copy; {{ new Date().getFullYear() }} AgentForge. All rights reserved.
        </p>
      </div>
    </div>

    <!-- Right: Auth form -->
    <div class="flex-1 flex items-center justify-center p-6 sm:p-12 bg-white dark:bg-gray-950">
      <div class="w-full max-w-sm">
        <!-- Mobile logo -->
        <div class="flex items-center gap-2.5 mb-10 lg:hidden">
          <div class="flex items-center justify-center w-9 h-9 rounded-xl bg-primary-100 dark:bg-primary-900/40">
            <UIcon name="i-lucide-bot" class="w-5 h-5 text-primary" />
          </div>
          <span class="text-lg font-bold">AgentForge</span>
        </div>

        <slot />
      </div>
    </div>
  </div>
</template>
