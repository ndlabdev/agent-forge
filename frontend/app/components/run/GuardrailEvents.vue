<script setup lang="ts">
import type { GuardrailEvent } from '~/types/guardrails'

const props = defineProps<{ events: GuardrailEvent[] }>()

const CHECK: Record<GuardrailEvent['check'], string> = {
  pii: 'Personal data',
  injection: 'Prompt injection',
  blocked_terms: 'Blocked term',
  rule_of_two: 'Rule of two',
  destination: 'Not an allowed destination',
  prompt_leak: 'Hidden instructions leaked',
  moderation: 'Harmful content',
  topics: 'Off its topics'
}
const WHERE: Record<GuardrailEvent['direction'], string> = {
  input: 'in the message',
  attachment: 'in an attached file',
  context: 'in the instructions and retrieved context',
  output: 'in the answer',
  tool_result: 'in a tool result',
  tool_call: 'in a tool call'
}
const ACTION: Record<GuardrailEvent['action'], { label: string, color: 'error' | 'warning' | 'info' | 'neutral' | 'success' }> = {
  blocked: { label: 'Blocked', color: 'error' },
  approval: { label: 'Needed approval', color: 'warning' },
  warned: { label: 'Model warned', color: 'warning' },
  masked: { label: 'Masked', color: 'info' },
  hidden: { label: 'Hidden from model', color: 'info' },
  logged: { label: 'Logged', color: 'neutral' },
  refused: { label: 'Refused', color: 'warning' }
}
const TYPE: Record<string, string> = {
  email: 'e-mail', phone: 'phone', credit_card: 'card', national_id: 'ID number', ssn: 'SSN',
  iban: 'IBAN', ip_address: 'IP', secret: 'secret'
}
const SIGNAL: Record<string, string> = {
  ignore_instructions: '“ignore instructions”', vi_ignore_instructions: '“ignore instructions” (VI)',
  new_instructions: 'new instructions', vi_new_instructions: 'new instructions (VI)', role_spoof: 'fake system message',
  persona_override: 'persona override', exfiltration: 'send data out', vi_exfiltration: 'send data out (VI)',
  reveal_prompt: 'reveal the prompt', addressed_to_ai: 'addressed to the AI', secrecy: 'hide from the user',
  urgent_command: 'urgent command', invisible_text: 'invisible text'
}

// Several "hidden" events (one per message / tool result) read better as one line.
const rows = computed(() => {
  const out: (GuardrailEvent & { times: number })[] = []
  for (const e of props.events) {
    const same = out.find(o => o.check === e.check && o.action === e.action && o.direction === e.direction && e.action === 'hidden')
    if (same) {
      same.times++
      for (const [k, v] of Object.entries(e.types ?? {})) same.types = { ...same.types, [k]: (same.types?.[k] ?? 0) + v }
    } else {
      out.push({ ...e, times: 1 })
    }
  }
  return out
})

function detail(e: GuardrailEvent & { count?: number }): string {
  const parts: string[] = []
  if (e.types) parts.push(Object.entries(e.types).map(([k, n]) => `${n} ${TYPE[k] ?? k}`).join(', '))
  if (e.signals?.length) parts.push(e.signals.map(s => SIGNAL[s] ?? s).join(', '))
  if (e.count) parts.push(`${e.count} match${e.count > 1 ? 'es' : ''}`)
  if (e.tool) parts.push(`from ${e.tool}`)
  if (e.step) parts.push(`step ${e.step}`)
  return parts.join(' · ')
}
</script>

<template>
  <div
    class="rounded-xl border border-default bg-default overflow-hidden"
    data-testid="guardrail-events"
  >
    <div class="flex items-center gap-2 px-5 py-3 bg-elevated/50">
      <UIcon
        name="i-lucide-shield-alert"
        class="size-4 text-rose-600 dark:text-rose-400"
      />
      <h3 class="text-sm font-semibold">
        Guardrails
      </h3>
      <span class="text-[11px] text-muted">{{ events.length }} event{{ events.length > 1 ? 's' : '' }}</span>
    </div>
    <ul class="divide-y divide-default">
      <li
        v-for="(e, i) in rows"
        :key="i"
        class="flex flex-wrap items-center gap-x-3 gap-y-1 px-5 py-2.5 text-xs"
      >
        <UBadge
          :label="ACTION[e.action]?.label ?? e.action"
          :color="ACTION[e.action]?.color ?? 'neutral'"
          variant="subtle"
          size="sm"
        />
        <span class="font-medium">{{ CHECK[e.check] ?? e.check }} {{ WHERE[e.direction] ?? '' }}</span>
        <span class="text-muted wrap-anywhere">{{ detail(e) }}</span>
      </li>
    </ul>
    <p class="px-5 py-2 text-[11px] text-muted border-t border-default">
      Only kinds and counts are recorded — never the matched text.
    </p>
  </div>
</template>
