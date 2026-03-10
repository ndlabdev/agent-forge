<script setup lang="ts">
import type { OrgOut } from '~/types/org'

const props = defineProps<{
  checkingOut: boolean
  checkingOutPack: string | null
  org?: OrgOut | null
  isOrgOwner?: boolean
}>()

const activeTarget = defineModel<string>('target', { default: 'personal' })

const emit = defineEmits<{
  buy: [pack: string]
}>()

const showOrgTab = computed(() => props.isOrgOwner && props.org)
const isOrgTarget = computed(() => activeTarget.value === 'organization' && showOrgTab.value)

const tabs = computed(() => {
  const items = [{ label: 'Personal', value: 'personal' }]
  if (showOrgTab.value) {
    items.push({ label: props.org?.name ?? 'Organization', value: 'organization' })
  }
  return items
})

function getButtonLabel(packKey: string, packPrice: number) {
  if (props.checkingOut && props.checkingOutPack === packKey) return 'Redirecting...'
  if (isOrgTarget.value) return `Buy for ${props.org?.name ?? 'Org'} — $${packPrice}`
  return `Buy for $${packPrice}`
}

const CREDIT_PACKS = Object.freeze([
  {
    key: '100',
    amount: 100,
    price: 5,
    originalPrice: 5,
    perCredit: '0.050',
    discount: 0,
    icon: 'i-lucide-box',
    label: 'Starter',
    desc: 'Try it out'
  },
  {
    key: '500',
    amount: 500,
    price: 22,
    originalPrice: 25,
    perCredit: '0.044',
    discount: 12,
    icon: 'i-lucide-boxes',
    label: 'Popular',
    desc: 'Most chosen by users',
    highlight: true
  },
  {
    key: '1500',
    amount: 1500,
    price: 55,
    originalPrice: 75,
    perCredit: '0.037',
    discount: 27,
    icon: 'i-lucide-container',
    label: 'Power Pack',
    desc: 'Best price per credit'
  }
])
</script>

<template>
  <section class="space-y-4">
    <div class="flex items-center justify-between px-1">
      <div>
        <h2 class="text-sm font-semibold">
          {{ isOrgTarget ? `Buy Credits for ${org?.name}` : 'Buy Credits' }}
        </h2>
        <p class="text-xs text-muted mt-0.5">
          {{ isOrgTarget ? 'Credits will be shared across all organization members' : 'One-time purchase — credits never expire' }}
        </p>
      </div>

      <!-- Personal / Organization toggle -->
      <UTabs
        v-if="showOrgTab"
        v-model="activeTarget"
        :items="tabs"
        size="xs"
        variant="pill"
      />
    </div>

    <!-- Org context banner -->
    <div
      v-if="showOrgTab && activeTarget === 'organization' && org"
      class="flex items-center gap-3 rounded-lg border border-indigo-200 dark:border-indigo-800/40 bg-indigo-50/50 dark:bg-indigo-950/20 px-4 py-2.5"
    >
      <UIcon
        name="i-lucide-building-2"
        class="size-4 text-indigo-500 shrink-0"
      />
      <p class="text-xs text-muted">
        Credits will be added to <span class="font-semibold text-default">{{ org.name }}</span>
        <span class="ml-1.5 tabular-nums">({{ org.credits }} credits)</span>
      </p>
    </div>

    <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
      <div
        v-for="pack in CREDIT_PACKS"
        :key="pack.key"
        class="relative flex flex-col rounded-xl border bg-default overflow-hidden transition-all"
        :class="[
          pack.highlight
            ? 'border-amber-400 dark:border-amber-500/60 shadow-md shadow-amber-500/10 dark:shadow-amber-500/5'
            : 'border-default hover:border-amber-300/50 dark:hover:border-amber-600/30'
        ]"
      >
        <!-- Highlight accent -->
        <div
          v-if="pack.highlight"
          class="h-1 bg-linear-to-r from-amber-400 to-orange-500"
        />

        <div class="flex flex-col flex-1 p-5">
          <!-- Header row -->
          <div class="flex items-center justify-between mb-3">
            <div class="flex items-center gap-2">
              <div
                class="flex items-center justify-center size-7 rounded-md shrink-0"
                :class="pack.highlight ? 'bg-amber-100 dark:bg-amber-900/30' : 'bg-muted/50'"
              >
                <UIcon
                  :name="pack.icon"
                  class="size-3.5"
                  :class="pack.highlight ? 'text-amber-600 dark:text-amber-400' : 'text-muted'"
                />
              </div>
              <h3 class="text-sm font-bold">
                {{ pack.label }}
              </h3>
            </div>
            <UBadge
              v-if="pack.highlight"
              color="warning"
              variant="subtle"
              size="xs"
            >
              Popular
            </UBadge>
            <UBadge
              v-else-if="pack.discount"
              color="success"
              variant="subtle"
              size="xs"
            >
              Save {{ pack.discount }}%
            </UBadge>
          </div>

          <!-- Description -->
          <p class="text-xs text-muted">
            {{ pack.desc }}
          </p>

          <!-- Credits amount -->
          <div class="flex items-baseline gap-1 mt-4 mb-5">
            <span class="text-3xl font-extrabold tabular-nums tracking-tight">{{ pack.amount.toLocaleString() }}</span>
            <span class="text-xs text-muted font-medium">credits</span>
          </div>

          <!-- Divider -->
          <div class="h-px bg-default mb-4" />

          <!-- Pricing breakdown -->
          <div class="space-y-2 flex-1">
            <div class="flex items-center justify-between">
              <span class="text-xs text-muted">Price</span>
              <div class="flex items-center gap-1.5">
                <span
                  v-if="pack.discount"
                  class="text-xs text-muted line-through tabular-nums"
                >${{ pack.originalPrice }}</span>
                <span class="text-sm font-bold tabular-nums">${{ pack.price }}</span>
              </div>
            </div>
            <div class="flex items-center justify-between">
              <span class="text-xs text-muted">Per credit</span>
              <span class="text-xs font-medium tabular-nums">${{ pack.perCredit }}</span>
            </div>
            <div
              v-if="pack.discount"
              class="flex items-center justify-between"
            >
              <span class="text-xs text-muted">You save</span>
              <span class="text-xs font-semibold text-emerald-600 dark:text-emerald-400 tabular-nums">${{ pack.originalPrice - pack.price }}</span>
            </div>
          </div>

          <!-- CTA -->
          <UButton
            block
            class="mt-5"
            :color="pack.highlight ? 'primary' : 'neutral'"
            :variant="pack.highlight ? 'solid' : 'soft'"
            size="sm"
            :loading="checkingOut && checkingOutPack === pack.key"
            :disabled="checkingOut && checkingOutPack !== pack.key"
            @click="emit('buy', pack.key)"
          >
            {{ getButtonLabel(pack.key, pack.price) }}
          </UButton>
        </div>
      </div>
    </div>
  </section>
</template>
