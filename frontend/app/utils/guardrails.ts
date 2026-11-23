/** Guardrails in words (docs/GUARDRAILS_PLAN.md): a config as short phrases —
 * for an organization's minimum, an agent's settings note, and versions. */
import type { GuardrailsConfig } from '~/types/guardrails'

const PII_IN: Record<string, string> = { log: 'logged', hide: 'hidden from the model', block: 'blocked' }
const PII_OUT: Record<string, string> = { log: 'logged', mask: 'masked', block: 'blocked' }
const INJ: Record<string, string> = { log: 'logged', warn: 'the model warned', block: 'withheld' }

export function guardrailsPhrases(c: Partial<GuardrailsConfig> | null | undefined): string[] {
  if (!c) return []
  const out: string[] = []
  if (c.pii?.input && c.pii.input !== 'off') out.push(`Personal data in messages ${PII_IN[c.pii.input]}`)
  if (c.pii?.output && c.pii.output !== 'off') out.push(`personal data in answers ${PII_OUT[c.pii.output]}`)
  if (c.injection?.mode && c.injection.mode !== 'off') {
    out.push(`prompt injection: ${INJ[c.injection.mode]}${c.injection.detector === 'model' ? ' (with a model\'s look)' : ''}`)
    if (c.injection.lock_actions) out.push('approval for actions after one')
  }
  if (c.blocked_terms?.mode && c.blocked_terms.mode !== 'off' && c.blocked_terms.terms?.length) {
    out.push(`${c.blocked_terms.terms.length} blocked term${c.blocked_terms.terms.length === 1 ? '' : 's'}`)
  }
  if (c.actions?.rule_of_two) out.push('rule of two')
  if (c.actions?.email_to?.length) out.push(`e-mail only to ${c.actions.email_to.length} address${c.actions.email_to.length === 1 ? '' : 'es'}/domains`)
  if (c.actions?.web_hosts?.length) out.push(`HTTP only to ${c.actions.web_hosts.length} host${c.actions.web_hosts.length === 1 ? '' : 's'}`)
  if (c.output?.moderation && c.output.moderation !== 'off') out.push(`harmful answers ${c.output.moderation === 'block' ? 'withheld' : 'logged'}`)
  if (c.output?.topics) out.push('kept to its topics')
  return out
}

export function guardrailsSentence(c: Partial<GuardrailsConfig> | null | undefined): string {
  const p = guardrailsPhrases(c)
  return p.length ? p.join(' · ') : 'Nothing on'
}
