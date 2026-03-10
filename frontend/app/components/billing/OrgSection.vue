<script setup lang="ts">
import type { OrgOut } from '~/types/org'
import { useOrgCheckoutMutation, useOrgPortalMutation } from '~/queries/useOrg'
import { getTier } from '~/utils/constants'

defineProps<{
  org: OrgOut
}>()

const toast = useToast()

const { mutate: orgCheckout, isPending: isOrgCheckingOut } = useOrgCheckoutMutation()
const checkingOutPack = ref<string | null>(null)

function buyOrgPack(pack: string) {
  checkingOutPack.value = pack
  orgCheckout(pack, {
    onSuccess: (res) => {
      if (res.data?.url) {
        window.location.href = res.data.url
      }
    },
    onError: (err: unknown) => {
      toast.add({ title: 'Checkout failed', description: getErrorMessage(err, 'Please try again.'), color: 'error' })
      checkingOutPack.value = null
    }
  })
}

const { mutate: openPortal, isPending: portalLoading } = useOrgPortalMutation()

function manageOrgBilling() {
  openPortal(undefined, {
    onSuccess: (res) => {
      if (res.data?.url) {
        window.location.href = res.data.url
      }
    },
    onError: (err: unknown) => {
      toast.add({ title: 'Failed to open portal', description: getErrorMessage(err, 'Please try again.'), color: 'error' })
    }
  })
}

const CREDIT_PACKS = Object.freeze([
  { key: '100', amount: 100, price: 5, label: 'Starter' },
  { key: '500', amount: 500, price: 22, label: 'Popular', highlight: true },
  { key: '1500', amount: 1500, price: 55, label: 'Power Pack' }
])
</script>

<template>
  <section class="space-y-4">
    <div class="px-1">
      <h2 class="text-sm font-semibold">
        Organization Billing
      </h2>
      <p class="text-xs text-muted mt-0.5">
        Manage credits and subscription for {{ org.name }}
      </p>
    </div>

    <div class="rounded-xl border border-default bg-default overflow-hidden">
      <!-- Org overview -->
      <div class="flex items-center gap-4 p-5 border-b border-default">
        <div class="flex items-center justify-center size-10 rounded-xl bg-indigo-100 dark:bg-indigo-900/30 shrink-0">
          <UIcon
            name="i-lucide-building-2"
            class="size-5 text-indigo-500"
          />
        </div>
        <div class="flex-1 min-w-0">
          <p class="text-sm font-semibold truncate">
            {{ org.name }}
          </p>
          <div class="flex items-center gap-3 mt-0.5">
            <span class="text-xs text-muted">
              {{ org.credits }} credits
            </span>
            <UBadge
              :color="getTier(org.tier).color"
              size="xs"
            >
              {{ getTier(org.tier).label }}
            </UBadge>
          </div>
        </div>
        <UButton
          label="Manage"
          icon="i-lucide-external-link"
          color="neutral"
          variant="outline"
          size="xs"
          :loading="portalLoading"
          @click="manageOrgBilling"
        />
      </div>

      <!-- Buy org credits -->
      <div class="p-5">
        <p class="text-xs font-medium text-muted mb-3">
          Buy Credits for Organization
        </p>
        <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <UButton
            v-for="pack in CREDIT_PACKS"
            :key="pack.key"
            :color="pack.highlight ? 'primary' : 'neutral'"
            :variant="pack.highlight ? 'soft' : 'outline'"
            size="sm"
            block
            :loading="isOrgCheckingOut && checkingOutPack === pack.key"
            :disabled="isOrgCheckingOut && checkingOutPack !== pack.key"
            @click="buyOrgPack(pack.key)"
          >
            {{ pack.amount }} credits — ${{ pack.price }}
          </UButton>
        </div>
      </div>
    </div>
  </section>
</template>
