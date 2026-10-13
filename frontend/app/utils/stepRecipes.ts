import type { PipelineStepDef } from '~/types/pipeline'

/**
 * Starting points for an agent with steps: the shape is filled in, the agents
 * are left for the owner to choose. Steps name each other by the ids given here.
 */
export interface StepRecipe {
  key: string
  label: string
  description: string
  icon: string
  steps: PipelineStepDef[]
}

export const STEP_RECIPES: StepRecipe[] = [
  {
    key: 'approve',
    label: 'Draft → approve → publish',
    description: 'One agent writes, you approve or send it back with a note, another finishes.',
    icon: 'i-lucide-user-check',
    steps: [
      { id: 'draft001', step_number: 1, step_type: 'agent', name: 'Draft', task_template: '{{input}}', on_error: 'stop' },
      { id: 'review01', step_number: 2, step_type: 'approval', approval: { message_template: '', timeout_seconds: 3600, on_reject: 'draft001' } },
      { id: 'publish1', step_number: 3, step_type: 'agent', name: 'Publish', task_template: 'Prepare this for publishing:\n\n{{previous}}', on_error: 'stop' }
    ]
  },
  {
    key: 'route',
    label: 'Classify → route',
    description: 'One agent decides what kind of request it is; only the matching agent answers.',
    icon: 'i-lucide-git-branch',
    steps: [
      { id: 'classify', step_number: 1, step_type: 'agent', name: 'Classify', task_template: 'Answer with one word — billing or technical — for this request:\n\n{{input}}', on_error: 'stop' },
      { id: 'billing1', step_number: 2, step_type: 'agent', name: 'Billing', task_template: '{{input}}', on_error: 'stop', when: { source: 'step:classify.result', operator: 'contains', value: 'billing' } },
      { id: 'technic1', step_number: 3, step_type: 'agent', name: 'Technical', task_template: '{{input}}', on_error: 'stop', when: { source: 'step:classify.result', operator: 'contains', value: 'technical' } }
    ]
  },
  {
    key: 'together',
    label: 'Several at once → one summary',
    description: 'Agents work on the same task at the same time; one more brings their answers together.',
    icon: 'i-lucide-split',
    steps: [
      { id: 'together', step_number: 1, step_type: 'parallel', on_error: 'continue', branches: [{ agent_id: '', task_template: '{{input}}' }, { agent_id: '', task_template: '{{input}}' }] },
      { id: 'summary1', step_number: 2, step_type: 'agent', name: 'Summary', task_template: 'Bring these together into one answer:\n\n{{previous}}', on_error: 'stop' }
    ]
  }
]
