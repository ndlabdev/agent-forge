<script setup lang="ts">
interface Props {
  curlExample: string
  pythonExample: string
  jsExample: string
  errorResponsesExample: string
}

defineProps<Props>()
</script>

<template>
  <div class="space-y-5">
    <div class="rounded-xl border border-default bg-default p-5 space-y-5">
      <div>
        <h3 class="text-sm font-semibold mb-2">
          Authentication
        </h3>
        <p class="text-sm text-muted leading-relaxed">
          All API requests require a Platform API Key passed via the <code class="font-mono text-xs bg-muted/30 px-1.5 py-0.5 rounded">X-API-Key</code> header. Keys are scoped to specific permissions.
        </p>
      </div>

      <div>
        <h4 class="text-xs font-semibold uppercase tracking-wider text-muted mb-2">
          Example Request
        </h4>
        <DeveloperCodeBlock
          :code="curlExample"
          lang="bash"
        />
      </div>

      <div>
        <h4 class="text-xs font-semibold uppercase tracking-wider text-muted mb-2">
          Available Scopes
        </h4>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">
          <div
            v-for="scope in VALID_SCOPES"
            :key="scope"
            class="flex items-center gap-2.5 rounded-lg border border-default px-3 py-2.5"
          >
            <UIcon
              name="i-lucide-shield-check"
              class="size-4 text-primary shrink-0"
            />
            <div>
              <code class="font-mono text-xs">{{ scope }}</code>
              <span class="text-xs text-muted ml-1.5">{{ SCOPE_LABELS[scope] }}</span>
            </div>
          </div>
        </div>
      </div>

      <div>
        <h4 class="text-xs font-semibold uppercase tracking-wider text-muted mb-2">
          Rate Limits
        </h4>
        <div class="text-sm text-muted space-y-2">
          <p>
            Rate limits are tiered by plan. Exceeding the limit returns <code class="font-mono text-xs bg-muted/30 px-1.5 py-0.5 rounded">429 Too Many Requests</code>.
          </p>
          <div class="grid grid-cols-3 gap-2 text-center">
            <div
              v-for="rl in RATE_LIMITS"
              :key="rl.tier"
              class="rounded-lg border border-default px-3 py-2"
            >
              <div class="text-xs text-muted">
                {{ rl.tier }}
              </div>
              <div class="text-sm font-semibold text-default">
                {{ rl.limit }}
              </div>
            </div>
          </div>
        </div>
      </div>

      <div>
        <h4 class="text-xs font-semibold uppercase tracking-wider text-muted mb-2">
          Error Responses
        </h4>
        <DeveloperCodeBlock
          :code="errorResponsesExample"
          lang="json"
        />
      </div>
    </div>

    <!-- Code Examples -->
    <div class="rounded-xl border border-default bg-default p-5 space-y-4">
      <h3 class="text-sm font-semibold">
        Code Examples
      </h3>

      <div>
        <h4 class="text-xs font-semibold text-muted mb-2">
          Python
        </h4>
        <DeveloperCodeBlock
          :code="pythonExample"
          lang="python"
        />
      </div>

      <div>
        <h4 class="text-xs font-semibold text-muted mb-2">
          JavaScript
        </h4>
        <DeveloperCodeBlock
          :code="jsExample"
          lang="javascript"
        />
      </div>
    </div>
  </div>
</template>
