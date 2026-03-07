<template>
  <div class="min-h-screen flex flex-col lg:flex-row">
    <!-- Left Panel - Branding (desktop only) -->
    <div class="hidden lg:flex lg:w-1/2 relative overflow-hidden bg-linear-to-br from-blue-600 via-blue-700 to-indigo-800 dark:from-blue-900 dark:via-indigo-950 dark:to-slate-950">
      <!-- Decorative circles -->
      <div class="absolute -top-24 -left-24 w-96 h-96 bg-white/10 rounded-full blur-3xl" />
      <div class="absolute bottom-0 right-0 w-125 h-125 bg-indigo-500/20 rounded-full blur-3xl" />
      <div class="absolute top-1/3 left-1/4 w-64 h-64 bg-blue-400/10 rounded-full blur-2xl" />

      <!-- Grid pattern overlay -->
      <div
        class="absolute inset-0 opacity-[0.03]"
        style="background-image: url('data:image/svg+xml,%3Csvg width=&quot;60&quot; height=&quot;60&quot; viewBox=&quot;0 0 60 60&quot; xmlns=&quot;http://www.w3.org/2000/svg&quot;%3E%3Cg fill=&quot;none&quot; fill-rule=&quot;evenodd&quot;%3E%3Cg fill=&quot;%23ffffff&quot; fill-opacity=&quot;1&quot;%3E%3Cpath d=&quot;M36 34v-4h-2v4h-4v2h4v4h2v-4h4v-2h-4zm0-30V0h-2v4h-4v2h4v4h2V6h4V4h-4zM6 34v-4H4v4H0v2h4v4h2v-4h4v-2H6zM6 4V0H4v4H0v2h4v4h2V6h4V4H6z&quot;/%3E%3C/g%3E%3C/g%3E%3C/svg%3E');"
      />

      <!-- Content -->
      <div class="relative z-10 flex flex-col justify-between p-12 text-white w-full">
        <div class="flex items-center gap-3">
          <div class="w-10 h-10 bg-white/20 backdrop-blur-sm rounded-xl flex items-center justify-center">
            <UIcon
              name="i-lucide-bot"
              class="w-6 h-6 text-white"
            />
          </div>
          <span class="text-xl font-bold tracking-tight">AgentForge</span>
        </div>

        <div class="space-y-6">
          <h1 class="text-4xl xl:text-5xl font-bold leading-tight">
            Build intelligent agents<br>
            <span class="text-blue-200">that work for you.</span>
          </h1>
          <p class="text-lg text-blue-100/80 max-w-md leading-relaxed">
            Design, deploy, and manage AI-powered agents with a powerful visual platform.
          </p>

          <div class="flex flex-col gap-4 pt-4">
            <div class="flex items-center gap-3">
              <div class="w-8 h-8 rounded-lg bg-white/10 flex items-center justify-center shrink-0">
                <UIcon
                  name="i-lucide-zap"
                  class="w-4 h-4 text-blue-200"
                />
              </div>
              <span class="text-sm text-blue-100/90">Lightning-fast agent execution</span>
            </div>
            <div class="flex items-center gap-3">
              <div class="w-8 h-8 rounded-lg bg-white/10 flex items-center justify-center shrink-0">
                <UIcon
                  name="i-lucide-shield-check"
                  class="w-4 h-4 text-blue-200"
                />
              </div>
              <span class="text-sm text-blue-100/90">Enterprise-grade security</span>
            </div>
            <div class="flex items-center gap-3">
              <div class="w-8 h-8 rounded-lg bg-white/10 flex items-center justify-center shrink-0">
                <UIcon
                  name="i-lucide-blocks"
                  class="w-4 h-4 text-blue-200"
                />
              </div>
              <span class="text-sm text-blue-100/90">Modular tool & plugin system</span>
            </div>
          </div>
        </div>

        <p class="text-sm text-blue-200/50">
          &copy; {{ new Date().getFullYear() }} AgentForge. All rights reserved.
        </p>
      </div>
    </div>

    <!-- Right Panel - Form -->
    <div class="w-full lg:w-1/2 flex flex-col min-h-screen lg:min-h-0 bg-gray-50 dark:bg-slate-950">
      <!-- Mobile header with gradient -->
      <div class="lg:hidden bg-linear-to-br from-blue-600 via-blue-700 to-indigo-800 dark:from-blue-900 dark:via-indigo-950 dark:to-slate-950 px-6 pt-10 pb-16 relative overflow-hidden">
        <div class="absolute -top-16 -right-16 w-48 h-48 bg-white/10 rounded-full blur-2xl" />
        <div class="absolute bottom-0 left-0 w-32 h-32 bg-indigo-500/20 rounded-full blur-2xl" />
        <div class="relative z-10 flex flex-col items-center gap-3">
          <div class="w-12 h-12 bg-white/20 backdrop-blur-sm rounded-xl flex items-center justify-center">
            <UIcon
              name="i-lucide-bot"
              class="w-7 h-7 text-white"
            />
          </div>
          <span class="text-xl font-bold tracking-tight text-white">AgentForge</span>
        </div>
      </div>

      <!-- Form area -->
      <div class="flex-1 flex items-start lg:items-center justify-center px-5 sm:px-8 -mt-8 lg:mt-0 pb-8 lg:py-12">
        <div class="w-full max-w-md">
          <UPageCard
            class="lg:shadow-none lg:bg-transparent lg:ring-0 lg:dark:bg-transparent"
          >
            <slot />
          </UPageCard>

          <!-- Mobile footer -->
          <p class="lg:hidden text-center text-xs text-gray-400 dark:text-gray-600 mt-6">
            &copy; {{ new Date().getFullYear() }} AgentForge. All rights reserved.
          </p>
        </div>
      </div>
    </div>
  </div>
</template>
