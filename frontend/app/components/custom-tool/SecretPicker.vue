<script setup lang="ts">
import { useSecretsQuery } from '~/queries/useSecrets'

const props = defineProps<{
  open: boolean
  targetField: string
  /** Whose tool it is: it runs only in agents of the same scope, so only the
   *  secrets of that scope can fill it (backend core/org_scope). */
  scope: 'personal' | 'org'
}>()

const emit = defineEmits<{
  close: []
  select: [secretName: string]
}>()

const { data, isLoading } = useSecretsQuery()
const secrets = computed(() => (data.value?.data ?? []).filter(s => s.is_active && s.scope === props.scope))

const search = ref('')
const filtered = computed(() => {
  if (!search.value) return secrets.value
  const q = search.value.toLowerCase()
  return secrets.value.filter(s =>
    s.name.toLowerCase().includes(q) || (s.description?.toLowerCase().includes(q))
  )
})
</script>

<template>
  <UModal
    :open="open"
    @close="$emit('close')"
  >
    <template #content>
      <div class="p-5 space-y-4">
        <!-- Header -->
        <div>
          <h3 class="text-base font-semibold">
            Insert Secret Reference
          </h3>
          <p class="text-xs text-muted mt-1 leading-relaxed">
            Pick a secret below. A secure placeholder will be inserted into your
            <span class="font-medium text-foreground">{{ targetField.replace('_json', '').replace('_', ' ') }}</span>
            field. The actual value is decrypted only at runtime.
          </p>
          <p class="text-xs text-muted mt-1">
            {{ scope === 'org'
              ? 'Only the organization\'s secrets are listed: this tool runs only in its agents.'
              : 'Only your secrets are listed: this tool runs only in your agents.' }}
          </p>
        </div>

        <!-- How it works -->
        <div class="rounded-lg bg-violet-50 dark:bg-violet-950/20 border border-violet-200 dark:border-violet-800 p-3">
          <div class="flex items-start gap-2">
            <UIcon
              name="i-lucide-info"
              class="size-4 text-violet-500 mt-0.5 shrink-0"
            />
            <div class="text-xs text-violet-700 dark:text-violet-300 leading-relaxed">
              <p class="font-medium">
                How it works
              </p>
              <p class="mt-0.5">
                Selecting <span class="font-mono bg-violet-100 dark:bg-violet-900/40 px-1 rounded">MY_TOKEN</span>
                inserts <span class="font-mono bg-violet-100 dark:bg-violet-900/40 px-1 rounded">&#123;&#123;MY_TOKEN&#125;&#125;</span>
                into your config. When the tool runs, this placeholder is replaced with the decrypted secret value.
              </p>
            </div>
          </div>
        </div>

        <!-- Search -->
        <UInput
          v-if="secrets.length > 5"
          v-model="search"
          placeholder="Filter secrets..."
          icon="i-lucide-search"
          size="sm"
          class="w-full"
        />

        <!-- Loading -->
        <div
          v-if="isLoading"
          class="space-y-2"
        >
          <USkeleton
            v-for="i in 3"
            :key="i"
            class="h-14 rounded-lg"
          />
        </div>

        <!-- Empty -->
        <div
          v-else-if="secrets.length === 0"
          class="text-center py-6"
        >
          <div class="flex items-center justify-center size-10 rounded-xl bg-muted/50 mx-auto mb-2">
            <UIcon
              name="i-lucide-lock-keyhole"
              class="size-5 text-muted"
            />
          </div>
          <p class="text-sm font-medium">
            No secrets yet
          </p>
          <p class="text-xs text-muted mt-0.5">
            Create secrets in Settings to use them here.
          </p>
          <UButton
            to="/settings/secrets"
            size="xs"
            variant="outline"
            class="mt-3"
            @click="$emit('close')"
          >
            Go to Secrets
          </UButton>
        </div>

        <!-- No search results -->
        <p
          v-else-if="filtered.length === 0"
          class="text-center text-xs text-muted py-4"
        >
          No secrets match your search
        </p>

        <!-- Secret list -->
        <div
          v-else
          class="space-y-1.5 max-h-56 overflow-y-auto"
        >
          <button
            v-for="secret in filtered"
            :key="secret.id"
            class="w-full flex items-center gap-3 px-3 py-3 rounded-lg border border-transparent hover:border-violet-200 dark:hover:border-violet-800 hover:bg-violet-50/50 dark:hover:bg-violet-950/20 transition-all text-left group"
            @click="emit('select', secret.name); emit('close')"
          >
            <div class="flex items-center justify-center size-8 rounded-lg bg-violet-100 dark:bg-violet-900/30 shrink-0">
              <UIcon
                name="i-lucide-lock-keyhole"
                class="size-3.5 text-violet-600 dark:text-violet-400"
              />
            </div>
            <div class="flex-1 min-w-0">
              <div class="flex items-center gap-2">
                <span class="text-sm font-mono font-semibold">{{ secret.name }}</span>
                <span class="text-[10px] font-mono text-violet-500 opacity-0 group-hover:opacity-100 transition-opacity">
                  &#123;&#123;{{ secret.name }}&#125;&#125;
                </span>
              </div>
              <p
                v-if="secret.description"
                class="text-xs text-muted truncate mt-0.5"
              >
                {{ secret.description }}
              </p>
            </div>
            <UIcon
              name="i-lucide-plus"
              class="size-4 text-muted opacity-0 group-hover:opacity-100 transition-opacity shrink-0"
            />
          </button>
        </div>
      </div>
    </template>
  </UModal>
</template>
