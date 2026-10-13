import type { EditorStep, PipelineStepDef, StepAgentInfo } from '~/types/pipeline'

/**
 * How the steps of a multi-step agent refer to each other — the client side of
 * backend/app/core/pipeline_refs.py.
 *
 * A step is stored by its id ({{step:ab12cd34.result}}), so moving or removing
 * a step never makes another one mean something else. People read and type
 * its number ({{step_2.result}}): `toDisplay` and `toStored` go between the two,
 * using the order the steps are in right now.
 */

const TAIL = '(?:\\.(\\d{1,2}))?\\.(?:result|output\\.([A-Za-z_]\\w{0,63}))'
const BY_ID = new RegExp(`\\{\\{\\s*step:([a-z0-9]{4,16})${TAIL}\\s*\\}\\}`, 'g')
const BY_NUMBER = new RegExp(`\\{\\{\\s*step_(\\d{1,3})${TAIL}\\s*\\}\\}`, 'g')
/** A step that was removed shows as step_? — which is not a reference any more. */
const GONE = /\{\{\s*step_\?[^{}]*\}\}/
const PLAIN = /\{\{\s*(input|previous)\s*\}\}/g

export interface StepRef {
  kind: 'input' | 'previous' | 'step'
  stepId?: string
  /** 1-based agent of a parallel step. */
  branch?: number
  field?: string
}

type Ordered = ReadonlyArray<{ id: string }>

function tail(branch?: string, field?: string): string {
  return `${branch ? `.${branch}` : ''}.${field ? `output.${field}` : 'result'}`
}

export function newStepId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(4))
  return Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('')
}

/** Stored text as people read it: ids become the numbers the steps have now. */
export function toDisplay(text: string, steps: Ordered): string {
  return (text ?? '').replace(BY_ID, (_whole, id: string, branch?: string, field?: string) => {
    const index = steps.findIndex(step => step.id === id)
    return `{{step_${index === -1 ? '?' : index + 1}${tail(branch, field)}}}`
  })
}

/** What was typed, as it is stored: numbers become the ids of the steps that have them now. */
export function toStored(text: string, steps: Ordered): string {
  return (text ?? '').replace(BY_NUMBER, (whole, number: string, branch?: string, field?: string) => {
    const step = steps[Number(number) - 1]
    return step ? `{{step:${step.id}${tail(branch, field)}}}` : whole
  })
}

/** The references in stored text. */
export function refsIn(text: string): StepRef[] {
  const found: StepRef[] = []
  for (const m of (text ?? '').matchAll(PLAIN)) found.push({ kind: m[1] as 'input' | 'previous' })
  for (const m of (text ?? '').matchAll(BY_ID)) {
    found.push({ kind: 'step', stepId: m[1], branch: m[2] ? Number(m[2]) : undefined, field: m[3] })
  }
  return found
}

/** A stored reference expression ("step:ab12.output.category"), parsed. */
export function parseSource(source: string): StepRef | null {
  const [ref] = refsIn(`{{${source}}}`)
  return ref ?? null
}

export function sourceOf(ref: StepRef): string {
  return `step:${ref.stepId}${tail(ref.branch ? String(ref.branch) : undefined, ref.field)}`
}

/** Every text of a step that can hold references. */
function textsOf(step: EditorStep): string[] {
  if (step.step_type === 'agent') return [step.task_template]
  if (step.step_type === 'parallel') return step.branches.map(b => b.task_template)
  return [step.approval.message_template]
}

function usesStep(step: EditorStep, id: string): boolean {
  return textsOf(step).some(text => refsIn(text).some(ref => ref.stepId === id))
    || parseSource(step.when?.source ?? '')?.stepId === id
    || (step.step_type === 'approval' && step.approval.on_reject === id)
}

function usesPrevious(step: EditorStep): boolean {
  // An approval without a question shows the result above.
  if (step.step_type === 'approval' && !step.approval.message_template.trim()) return true
  return textsOf(step).some(text => refsIn(text).some(ref => ref.kind === 'previous'))
}

/** The numbers of the steps that use the step with this id — by naming it, or
 *  by being the step right below it and taking "the result above". */
export function usersOf(id: string, steps: EditorStep[]): number[] {
  const at = steps.findIndex(step => step.id === id)
  return steps.flatMap((step, index) => {
    if (step.id === id) return []
    return usesStep(step, id) || (index === at + 1 && usesPrevious(step)) ? [index + 1] : []
  })
}

// ── What a step is called, and what it does, in words ──

export function agentName(agentId: string | undefined, agents: Record<string, StepAgentInfo>): string {
  return (agentId && agents[agentId]?.name) || 'an agent'
}

export function titleOf(step: EditorStep | PipelineStepDef, agents: Record<string, StepAgentInfo> = {}): string {
  if (step.name) return step.name
  if (step.step_type === 'approval') return 'Ask me to approve'
  if (step.step_type === 'parallel') {
    const names = (step.branches ?? []).map(b => ('agent_name' in b && b.agent_name) || agentName(b.agent_id, agents))
    return names.length ? names.join(' + ') : 'Agents at the same time'
  }
  return ('agent_name' in step && step.agent_name) || agentName(step.agent_id, agents)
}

function quoted(value: string): string {
  return `“${value}”`
}

const OPERATOR_WORDS: Record<string, string> = {
  is: 'is',
  is_not: 'is not',
  contains: 'contains',
  not_contains: 'doesn\'t contain',
  has_result: 'has a result',
  no_result: 'has no result'
}

/** "step 1 · category" for a reference to a step. */
export function refWords(ref: StepRef, steps: Ordered, branchNames: string[] = []): string {
  const index = steps.findIndex(step => step.id === ref.stepId)
  const where = index === -1 ? 'a step that was removed' : `step ${index + 1}`
  if (ref.field) return `${where} · ${ref.field}`
  if (ref.branch) return `${where} · ${branchNames[ref.branch - 1] ?? `agent ${ref.branch}`}`
  return where
}

export function whenWords(step: EditorStep | PipelineStepDef, steps: Ordered): string {
  if (!step.when) return ''
  const ref = parseSource(step.when.source)
  const what = ref ? refWords(ref, steps) : 'a step above'
  const operator = OPERATOR_WORDS[step.when.operator] ?? step.when.operator
  return step.when.operator === 'has_result' || step.when.operator === 'no_result'
    ? `only when ${what} ${operator}`
    : `only when ${what} ${operator} ${quoted(step.when.value)}`
}

function list(words: string[]): string {
  if (words.length <= 1) return words.join('')
  return `${words.slice(0, -1).join(', ')} and ${words[words.length - 1]}`
}

/** What a text is made from: "the task you give the agent and the result of step 1". */
function inputsWords(texts: string[], steps: Ordered): string {
  const refs = texts.flatMap(refsIn)
  const words: string[] = []
  if (refs.some(ref => ref.kind === 'input')) words.push('the task you give the agent')
  if (refs.some(ref => ref.kind === 'previous')) words.push('the result above')
  const stepsUsed = [...new Set(refs.filter(ref => ref.kind === 'step').map(ref => refWords({ ...ref, branch: undefined, field: undefined }, steps)))]
  if (stepsUsed.length) words.push(`the result of ${list(stepsUsed)}`)
  return list(words)
}

function waitWords(seconds: number): string {
  if (seconds % 3600 === 0) return `${seconds / 3600} hour${seconds === 3600 ? '' : 's'}`
  return `${Math.round(seconds / 60)} minutes`
}

/** One or two sentences saying what the step does — written from its settings. */
export function summaryOf(step: EditorStep, steps: EditorStep[], agents: Record<string, StepAgentInfo>): string {
  const sentences: string[] = []
  if (step.step_type === 'agent') {
    const uses = inputsWords([step.task_template], steps)
    sentences.push(`Runs ${agentName(step.agent_id, agents)}${uses ? ` with ${uses}` : ''}${step.research ? `, as Deep Research (${step.research.depth})` : ''}.`)
    if (step.on_error === 'continue') sentences.push('If it fails, the run goes on without it.')
  } else if (step.step_type === 'parallel') {
    const names = step.branches.map(b => agentName(b.agent_id, agents))
    const uses = inputsWords(step.branches.map(b => b.task_template), steps)
    sentences.push(`Runs ${list(names)} at the same time${uses ? `, with ${uses}` : ''}.`)
    if (step.on_error === 'continue') sentences.push('If one fails, the run goes on with the others.')
  } else {
    const shows = step.approval.message_template.trim() ? 'your question' : 'the result above'
    sentences.push(`Pauses and shows you ${shows}.`)
    const backIndex = steps.findIndex(s => s.id === step.approval.on_reject)
    sentences.push(backIndex === -1
      ? 'If you reject, the run stops.'
      : `If you reject, step ${backIndex + 1} is redone with your note (up to 5 rounds).`)
    sentences.push(`Waits up to ${waitWords(step.approval.timeout_seconds)}.`)
  }
  return sentences.join(' ')
}

// ── What stops the steps from being saved ──

export interface StepProblem {
  /** Index of the step, or -1 for the list as a whole. */
  index: number
  message: string
}

function refProblem(ref: StepRef, index: number, steps: EditorStep[], what: string): string | null {
  if (ref.kind === 'input') return null
  if (ref.kind === 'previous') return index === 0 ? `${what} uses the result above, but this is the first step.` : null
  const target = steps.findIndex(step => step.id === ref.stepId)
  if (target === -1) return `${what} uses a step that was removed.`
  if (target >= index) return `${what} uses step ${target + 1}, which runs later. Move this step below it.`
  const named = steps[target]!
  if (ref.branch && (named.step_type !== 'parallel' || ref.branch > named.branches.length)) {
    return `${what} names agent ${ref.branch} of step ${target + 1}, which has no such agent.`
  }
  if (ref.field && named.step_type !== 'agent') return `${what} reads a field of step ${target + 1}, which is not an agent step.`
  return null
}

export function problemsOf(steps: EditorStep[]): StepProblem[] {
  const problems: StepProblem[] = []
  const add = (index: number, message: string | null) => {
    if (message) problems.push({ index, message })
  }
  if (!steps.length) add(-1, 'Add at least one step.')
  if (steps.length > 20) add(-1, 'An agent can have up to 20 steps.')

  steps.forEach((step, index) => {
    const texts: [string, string][] = []
    if (step.step_type === 'agent') {
      if (!step.agent_id) add(index, 'Choose the agent this step runs.')
      if (!step.task_template.trim()) add(index, 'Write the task for this step.')
      texts.push([step.task_template, 'The task'])
    } else if (step.step_type === 'parallel') {
      if (step.branches.some(b => !b.agent_id)) add(index, 'Choose an agent for each of them.')
      if (step.branches.some(b => !b.task_template.trim())) add(index, 'Write a task for each agent.')
      step.branches.forEach(b => texts.push([b.task_template, 'A task']))
    } else {
      if (index === 0) add(index, 'An approval needs a step above it — there is nothing to approve yet.')
      texts.push([step.approval.message_template, 'The question'])
      if (step.approval.on_reject) {
        const back = steps.findIndex(s => s.id === step.approval.on_reject)
        if (back === -1) add(index, 'A rejection goes back to a step that was removed.')
        else if (back >= index) add(index, 'A rejection can only go back to a step above this one.')
        else if (steps[back]!.step_type === 'approval') add(index, 'A rejection goes back to a step that does work, not to another approval.')
      }
    }
    for (const [text, what] of texts) {
      if (text.length > 10000) add(index, `${what} is longer than 10,000 characters.`)
      if (GONE.test(toDisplay(text, steps))) add(index, `${what} uses a step that was removed.`)
      for (const ref of refsIn(text)) add(index, refProblem(ref, index, steps, what))
      // A number that was typed and matches no step stays a number in the stored text.
      for (const m of text.matchAll(BY_NUMBER)) add(index, `${what} uses step ${m[1]}, which doesn't exist.`)
    }
    if (step.when) {
      const ref = parseSource(step.when.source)
      if (!ref || ref.kind !== 'step') add(index, 'Choose what its condition looks at.')
      else add(index, refProblem(ref, index, steps, 'Its condition'))
      const needsValue = step.when.operator !== 'has_result' && step.when.operator !== 'no_result'
      if (needsValue && !step.when.value.trim()) add(index, 'Its condition needs something to compare with.')
    }
  })
  // The same message once per step.
  return problems.filter((p, i) => problems.findIndex(q => q.index === p.index && q.message === p.message) === i)
}

// ── Between what the server stores and what the editor edits ──

export function toEditorStep(step: PipelineStepDef): EditorStep {
  const base = { id: step.id || newStepId(), name: step.name ?? '', when: step.when ? { ...step.when } : null }
  if (step.step_type === 'parallel') {
    return {
      ...base,
      step_type: 'parallel',
      on_error: step.on_error === 'continue' ? 'continue' : 'stop',
      branches: (step.branches ?? []).map(b => ({ agent_id: b.agent_id, task_template: b.task_template }))
    }
  }
  if (step.step_type === 'approval') {
    return {
      ...base,
      step_type: 'approval',
      approval: {
        message_template: step.approval?.message_template ?? '',
        timeout_seconds: step.approval?.timeout_seconds ?? 3600,
        on_reject: step.approval?.on_reject ?? null
      }
    }
  }
  return {
    ...base,
    step_type: 'agent',
    agent_id: step.agent_id ?? '',
    task_template: step.task_template ?? '',
    on_error: step.on_error === 'continue' ? 'continue' : 'stop',
    research: step.research ?? null
  }
}

/** A step as the API takes it (the server gives it its number). */
export function toPayloadStep(step: EditorStep): Record<string, unknown> {
  const common = { id: step.id, name: step.name.trim() || undefined, when: step.when ?? undefined }
  if (step.step_type === 'parallel') {
    return { ...common, step_type: 'parallel', on_error: step.on_error, branches: step.branches }
  }
  if (step.step_type === 'approval') {
    return { ...common, step_type: 'approval', approval: { ...step.approval, on_reject: step.approval.on_reject ?? undefined } }
  }
  return {
    ...common,
    step_type: 'agent',
    agent_id: step.agent_id,
    task_template: step.task_template,
    on_error: step.on_error,
    research: step.research ?? undefined
  }
}

export function blankStep(type: EditorStep['step_type'], isFirst: boolean): EditorStep {
  const base = { id: newStepId(), name: '', when: null }
  // A step that isn't the first starts from what the step above made.
  const start = isFirst ? '{{input}}' : '{{previous}}'
  if (type === 'parallel') {
    return {
      ...base,
      step_type: 'parallel',
      on_error: 'stop',
      branches: [{ agent_id: '', task_template: start }, { agent_id: '', task_template: start }]
    }
  }
  if (type === 'approval') {
    return { ...base, step_type: 'approval', approval: { message_template: '', timeout_seconds: 3600, on_reject: null } }
  }
  return { ...base, step_type: 'agent', agent_id: '', task_template: start, on_error: 'stop', research: null }
}
