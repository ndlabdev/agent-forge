<script setup lang="ts">
import { useSubscribeMutation } from '~/queries/useBilling'
import { COMPARE, PLANS, PLAN_KEYS, type PlanKey } from '~/utils/plans'

const props = defineProps<{
  currentTier: string
}>()

const { mutate: subscribe, isPending } = useSubscribeMutation()
const subscribingPlan = ref<string | null>(null)
const toast = useToast()

// The plans (one source with the landing page), with which one you are on.
const plans = computed(() => PLANS.map(plan => ({ ...plan, isCurrent: props.currentTier === plan.key })))

function getButtonLabel(key: PlanKey) {
  if (key === props.currentTier) return 'Current Plan'
  if (key === 'free') return 'Free Tier'
  const currentIdx = PLAN_KEYS.indexOf(props.currentTier as PlanKey)
  const planIdx = PLAN_KEYS.indexOf(key)
  return planIdx > currentIdx ? `Upgrade to ${key === 'pro' ? 'Pro' : 'Business'}` : 'Switch Plan'
}

function handleSubscribe(key: PlanKey) {
  if (key === 'free' || key === props.currentTier) return
  subscribingPlan.value = key
  subscribe(key, {
    onSuccess: (res) => {
      if (res.data?.url) {
        window.location.href = res.data.url
      }
    },
    onError: (err: unknown) => {
      toast.add({ title: 'Subscription failed', description: getErrorMessage(err, 'Please try again.'), color: 'error' })
      subscribingPlan.value = null
    }
  })
}

// ── Comparison table (utils/plans, shared with /pricing) ─────

const compareData = COMPARE

const compareOpen = ref(false)

function cellClass(val: string) {
  if (val === '✓') return 'text-emerald-500 font-semibold'
  if (val === '—') return 'text-muted/50'
  return 'tabular-nums font-medium'
}
</script>

<template>
  <section class="space-y-4">
    <div class="px-1">
      <h2 class="text-sm font-semibold">
        Plans
      </h2>
      <p class="text-xs text-muted mt-0.5">
        Choose the plan that fits your workflow
      </p>
    </div>

    <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
      <div
        v-for="plan in plans"
        :key="plan.key"
        class="relative flex flex-col rounded-xl border bg-default overflow-hidden transition-all"
        :class="[
          plan.highlight
            ? 'border-primary shadow-md shadow-primary/10 dark:shadow-primary/5'
            : plan.isCurrent
              ? 'border-primary/30'
              : 'border-default hover:border-primary/20'
        ]"
      >
        <!-- Highlight accent -->
        <div
          v-if="plan.highlight"
          class="h-1 bg-linear-to-r from-primary-400 to-primary-600"
        />

        <div class="flex flex-col flex-1 p-5">
          <!-- Header row -->
          <div class="flex items-center justify-between mb-3">
            <div class="flex items-center gap-2">
              <div
                class="flex items-center justify-center size-7 rounded-md shrink-0"
                :class="plan.highlight ? 'bg-primary/10' : 'bg-muted/50'"
              >
                <UIcon
                  :name="plan.icon"
                  class="size-3.5"
                  :class="plan.highlight ? 'text-primary' : 'text-muted'"
                />
              </div>
              <h3 class="text-sm font-bold">
                {{ plan.name }}
              </h3>
            </div>
            <UBadge
              v-if="plan.isCurrent"
              color="success"
              variant="subtle"
              size="xs"
            >
              Current
            </UBadge>
            <UBadge
              v-else-if="plan.highlight"
              color="primary"
              variant="subtle"
              size="xs"
            >
              Recommended
            </UBadge>
          </div>

          <!-- Description -->
          <p class="text-xs text-muted">
            {{ plan.desc }}
          </p>

          <!-- Price -->
          <div class="flex items-baseline gap-0.5 mt-4 mb-4">
            <span class="text-3xl font-extrabold tabular-nums tracking-tight">{{ plan.price }}</span>
            <span class="text-xs text-muted font-medium">{{ plan.period }}</span>
          </div>

          <!-- Credits Callout -->
          <div
            class="rounded-lg px-3.5 py-2.5 mb-4"
            :class="plan.highlight
              ? 'bg-primary/8 border border-primary/15'
              : 'bg-muted/30 border border-default'"
          >
            <div class="flex items-center gap-3">
              <UIcon
                name="i-lucide-coins"
                class="size-4 shrink-0"
                :class="plan.highlight ? 'text-primary' : 'text-amber-500'"
              />
              <div class="flex items-baseline gap-1.5">
                <span
                  class="text-base font-bold tabular-nums"
                  :class="plan.highlight ? 'text-primary' : ''"
                >
                  {{ plan.credits }}
                </span>
                <span class="text-[11px] text-muted font-medium">credits {{ plan.creditsNote }}</span>
              </div>
            </div>
            <p class="text-[10px] text-muted mt-1 pl-7">
              {{ plan.creditsHint }}
            </p>
          </div>

          <!-- Inheritance note (Pro/Business) -->
          <p
            v-if="plan.inheritsFrom"
            class="flex items-center gap-1.5 text-[11px] font-medium text-muted mb-3 px-0.5"
          >
            <UIcon
              name="i-lucide-corner-down-right"
              class="size-3 shrink-0"
            />
            Everything in {{ plan.inheritsFrom === 'free' ? 'Free' : 'Pro' }}, plus:
          </p>

          <!-- Feature Groups -->
          <div class="space-y-3 flex-1">
            <div
              v-for="group in plan.featureGroups"
              :key="group.title"
            >
              <p class="text-[10px] font-semibold uppercase tracking-wider text-muted/70 mb-1.5 px-0.5">
                {{ group.title }}
              </p>
              <ul class="space-y-1.5">
                <li
                  v-for="feature in group.items"
                  :key="feature.label"
                  class="flex items-center gap-2"
                >
                  <UIcon
                    :name="feature.icon"
                    class="size-3.5 shrink-0"
                    :class="feature.iconClass"
                  />
                  <span class="text-xs text-muted leading-snug">{{ feature.label }}</span>
                </li>
              </ul>
            </div>
          </div>

          <!-- CTA -->
          <UButton
            block
            class="mt-5"
            :color="plan.highlight && !plan.isCurrent ? 'primary' : 'neutral'"
            :variant="plan.isCurrent ? 'outline' : plan.highlight ? 'solid' : 'soft'"
            size="sm"
            :disabled="plan.isCurrent || plan.key === 'free' || (isPending && subscribingPlan !== plan.key)"
            :loading="isPending && subscribingPlan === plan.key"
            @click="handleSubscribe(plan.key)"
          >
            {{ isPending && subscribingPlan === plan.key ? 'Redirecting...' : getButtonLabel(plan.key) }}
          </UButton>
        </div>
      </div>
    </div>

    <!-- Compare All Features -->
    <div class="rounded-xl border border-default bg-default overflow-hidden">
      <button
        class="flex items-center justify-between w-full px-5 py-3.5 text-left hover:bg-muted/30 transition-colors"
        @click="compareOpen = !compareOpen"
      >
        <div class="flex items-center gap-2.5">
          <UIcon
            name="i-lucide-table"
            class="size-4 text-muted"
          />
          <span class="text-sm font-semibold">
            Compare all features
          </span>
          <span class="text-xs text-muted">— side-by-side detail</span>
        </div>
        <UIcon
          name="i-lucide-chevron-down"
          class="size-4 text-muted transition-transform duration-200"
          :class="compareOpen ? 'rotate-180' : ''"
        />
      </button>

      <Transition
        enter-active-class="transition-all duration-200 ease-out"
        enter-from-class="opacity-0 max-h-0"
        enter-to-class="opacity-100 max-h-[3000px]"
        leave-active-class="transition-all duration-150 ease-in"
        leave-from-class="opacity-100 max-h-[3000px]"
        leave-to-class="opacity-0 max-h-0"
      >
        <div
          v-if="compareOpen"
          class="overflow-hidden"
        >
          <div class="border-t border-default overflow-x-auto">
            <table class="w-full text-xs">
              <thead class="bg-muted/30">
                <tr>
                  <th class="text-left font-semibold px-4 py-2.5 w-2/5">
                    Feature
                  </th>
                  <th class="font-semibold px-4 py-2.5 w-1/5">
                    Free
                  </th>
                  <th class="font-semibold px-4 py-2.5 w-1/5 bg-primary/5 text-primary">
                    Pro
                  </th>
                  <th class="font-semibold px-4 py-2.5 w-1/5">
                    Business
                  </th>
                </tr>
              </thead>
              <tbody>
                <template
                  v-for="cat in compareData"
                  :key="cat.title"
                >
                  <tr class="bg-muted/15">
                    <td
                      colspan="4"
                      class="px-4 py-2 text-[10px] font-bold uppercase tracking-wider text-muted"
                    >
                      {{ cat.title }}
                    </td>
                  </tr>
                  <tr
                    v-for="row in cat.rows"
                    :key="row.label"
                    class="border-t border-default"
                    :class="row.highlight ? 'bg-amber-50/30 dark:bg-amber-950/10' : ''"
                  >
                    <td class="px-4 py-2 text-muted">
                      {{ row.label }}
                    </td>
                    <td
                      class="px-4 py-2 text-center"
                      :class="cellClass(row.free)"
                    >
                      {{ row.free }}
                    </td>
                    <td
                      class="px-4 py-2 text-center bg-primary/5"
                      :class="cellClass(row.pro)"
                    >
                      {{ row.pro }}
                    </td>
                    <td
                      class="px-4 py-2 text-center"
                      :class="cellClass(row.business)"
                    >
                      {{ row.business }}
                    </td>
                  </tr>
                </template>
              </tbody>
            </table>
          </div>
        </div>
      </Transition>
    </div>
  </section>
</template>
