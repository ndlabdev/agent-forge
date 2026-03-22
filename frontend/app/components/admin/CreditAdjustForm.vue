<script setup lang="ts">
import { creditAdjustmentSchema, type CreditAdjustmentForm } from '~/validations/admin'
import { useAdminAdjustCreditsMutation } from '~/queries/useAdmin'

const toast = useToast()
const { mutateAsync: adjustCredits, isPending } = useAdminAdjustCreditsMutation()

const targetTypeOptions = [
  { label: 'User', value: 'user', icon: 'i-lucide-user' },
  { label: 'Organization', value: 'org', icon: 'i-lucide-building-2' }
]

const initialState: CreditAdjustmentForm = {
  target_type: 'user',
  target_id: '',
  amount: 0,
  reason: ''
}

const state = reactive<CreditAdjustmentForm>({ ...initialState })

const { searchQuery, options, isSearching, getSelectedLabel } = useAdminTargetSearch(
  toRef(() => state.target_type)
)

const selectedLabel = computed(() => getSelectedLabel(state.target_id))

// Reset target when type changes
watch(() => state.target_type, () => {
  state.target_id = ''
  searchQuery.value = ''
})

function resetForm() {
  Object.assign(state, { ...initialState })
  searchQuery.value = ''
}

async function onSubmit() {
  try {
    const payload = state.target_type === 'user'
      ? { user_id: state.target_id, amount: state.amount, reason: state.reason }
      : { org_id: state.target_id, amount: state.amount, reason: state.reason }

    const result = await adjustCredits(payload)
    toast.add({ title: result.message, color: 'success' })
    resetForm()
  } catch (err: unknown) {
    toast.add({ title: 'Adjustment failed', description: getErrorMessage(err), color: 'error' })
  }
}

const isDeduction = computed(() => state.amount < 0)
const targetLabel = computed(() => state.target_type === 'user' ? 'User' : 'Organization')
</script>

<template>
  <section class="space-y-3">
    <div class="px-1">
      <h2 class="text-sm font-semibold">
        Credit Adjustment
      </h2>
      <p class="text-xs text-muted mt-0.5">
        Manually add or deduct credits. All changes are recorded in the audit trail.
      </p>
    </div>

    <UForm
      :schema="creditAdjustmentSchema"
      :state="state"
      class="rounded-xl border border-default bg-default"
      @submit="onSubmit"
    >
      <div class="p-5 space-y-4">
        <!-- Row 1: Target Type + Target Search -->
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <UFormField
            label="Target Type"
            name="target_type"
            required
          >
            <URadioGroup
              v-model="state.target_type"
              :items="targetTypeOptions"
              orientation="horizontal"
            />
          </UFormField>

          <UFormField
            :label="targetLabel"
            name="target_id"
            required
          >
            <USelectMenu
              v-model="state.target_id"
              v-model:search-term="searchQuery"
              :items="options"
              :loading="isSearching"
              value-key="value"
              :placeholder="`Search ${targetLabel.toLowerCase()} by ${state.target_type === 'user' ? 'email or name' : 'name'}...`"
              icon="i-lucide-search"
              class="w-full"
            >
              <template #item="{ item }">
                <div class="flex items-center justify-between w-full gap-2">
                  <span class="truncate">{{ item.label }}</span>
                  <span class="text-[10px] text-muted tabular-nums shrink-0">{{ item.suffix }}</span>
                </div>
              </template>
            </USelectMenu>
          </UFormField>
        </div>

        <!-- Selected target info -->
        <div
          v-if="state.target_id && selectedLabel"
          class="flex items-center gap-2 rounded-lg bg-muted/40 px-3 py-2"
        >
          <UIcon
            :name="state.target_type === 'user' ? 'i-lucide-user-check' : 'i-lucide-building-2'"
            class="size-3.5 text-muted shrink-0"
          />
          <span class="text-xs text-muted">
            Selected: <span class="font-medium text-default">{{ selectedLabel }}</span>
          </span>
          <span class="text-[10px] font-mono text-muted ml-auto">{{ state.target_id.slice(0, 8) }}...</span>
        </div>

        <!-- Row 2: Amount (full width) -->
        <UFormField
          label="Credit Amount"
          name="amount"
          required
          hint="Positive = add, negative = deduct"
        >
          <UInput
            v-model.number="state.amount"
            type="number"
            placeholder="0"
            icon="i-lucide-coins"
            class="w-full"
          />
        </UFormField>

        <!-- Preview Banner -->
        <div
          v-if="state.amount !== 0"
          class="flex items-center gap-2 rounded-lg px-3 py-2"
          :class="isDeduction
            ? 'bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-800/40'
            : 'bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800/40'"
        >
          <UIcon
            :name="isDeduction ? 'i-lucide-trending-down' : 'i-lucide-trending-up'"
            class="size-4 shrink-0"
            :class="isDeduction ? 'text-red-500' : 'text-emerald-500'"
          />
          <span
            class="text-xs"
            :class="isDeduction ? 'text-red-700 dark:text-red-300' : 'text-emerald-700 dark:text-emerald-300'"
          >
            {{ isDeduction ? 'Deducting' : 'Adding' }}
            <strong class="tabular-nums">{{ Math.abs(state.amount) }}</strong>
            credits
            <template v-if="selectedLabel">
              for <strong>{{ selectedLabel }}</strong>
            </template>
          </span>
        </div>

        <!-- Row 3: Reason (full width) -->
        <UFormField
          label="Reason"
          name="reason"
          required
          :hint="`${state.reason.length}/500`"
        >
          <UTextarea
            v-model="state.reason"
            placeholder="Reason for this adjustment (required for audit trail)"
            :rows="2"
            :maxlength="500"
            class="w-full"
          />
        </UFormField>
      </div>

      <!-- Footer -->
      <div class="flex items-center justify-between border-t border-default px-5 py-3">
        <UButton
          label="Reset"
          variant="ghost"
          color="neutral"
          size="xs"
          icon="i-lucide-rotate-ccw"
          :disabled="isPending"
          @click="resetForm"
        />
        <UButton
          type="submit"
          size="sm"
          :label="isDeduction ? 'Deduct Credits' : 'Add Credits'"
          :icon="isDeduction ? 'i-lucide-minus-circle' : 'i-lucide-plus-circle'"
          :color="isDeduction ? 'error' : 'primary'"
          :loading="isPending"
        />
      </div>
    </UForm>
  </section>
</template>
