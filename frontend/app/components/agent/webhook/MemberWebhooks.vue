<script setup lang="ts">
import type { MemberWebhook } from '~/types/webhook'
import { useMemberWebhooksQuery, useDisableMemberWebhookMutation } from '~/queries/useWebhooks'

// What members run this organization's agent with, for the organization's
// owner: each member's webhook, and turning one off. Nothing for anyone else.
const props = defineProps<{ agentId: string }>()
const toast = useToast()
const { data } = useMemberWebhooksQuery(() => props.agentId)
const hooks = computed(() => data.value?.meta?.can_manage ? data.value.data : [])
const disable = useDisableMemberWebhookMutation(() => props.agentId)
const confirming = ref<MemberWebhook | null>(null)

async function onDisable() {
  const hook = confirming.value
  confirming.value = null
  if (!hook) return
  try {
    await disable.mutateAsync(hook.id)
    toast.add({ title: `${hook.owner_name}'s webhook is off`, description: 'They were told, and only they can turn it back on.', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Could not turn it off', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <div
    v-if="hooks.length"
    class="rounded-xl border border-default p-5 space-y-3"
    data-testid="member-webhooks"
  >
    <div>
      <h3 class="text-sm font-semibold">
        Members' webhooks
      </h3>
      <p class="text-xs text-muted">
        Each member's webhook runs this agent as them, on the organization's credits. You can turn one off.
      </p>
    </div>
    <div class="divide-y divide-default">
      <div
        v-for="hook in hooks"
        :key="hook.id"
        class="flex items-center gap-3 py-2 text-sm"
      >
        <div class="flex-1 min-w-0">
          <div class="flex items-center gap-2">
            <span class="font-medium truncate">{{ hook.owner_name }}</span>
            <UBadge
              :color="hook.is_active ? 'success' : 'neutral'"
              variant="subtle"
              size="xs"
            >
              {{ hook.is_active ? 'On' : 'Off' }}
            </UBadge>
          </div>
          <p class="text-xs text-muted">
            {{ hook.total_triggers }} trigger{{ hook.total_triggers === 1 ? '' : 's' }}<template v-if="hook.last_triggered_at">
              · last {{ formatTimeAgo(hook.last_triggered_at) }}
            </template>
            · callback: {{ hook.callback_host ?? 'none' }}
          </p>
        </div>
        <UButton
          v-if="hook.is_active"
          size="xs"
          color="error"
          variant="soft"
          :loading="disable.isPending.value"
          :data-testid="`member-webhook-off-${hook.user_id}`"
          @click="confirming = hook"
        >
          Turn off
        </UButton>
      </div>
    </div>

    <CommonConfirmModal
      :open="!!confirming"
      title="Turn this webhook off?"
      :description="`${confirming?.owner_name ?? 'The member'}'s trigger URL will start nothing and no callbacks will be sent. They are told; only they can turn it back on.`"
      confirm-label="Turn off"
      @close="confirming = null"
      @confirm="onDisable"
    />
  </div>
</template>
