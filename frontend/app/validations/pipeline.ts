import * as v from 'valibot'

const conditionSchema = v.object({
  source: v.pipe(v.string(), v.nonEmpty('Source is required')),
  operator: v.picklist([
    'contains',
    'not_contains',
    'equals',
    'not_equals',
    'regex_match',
    'is_empty',
    'is_not_empty'
  ]),
  value: v.pipe(v.string(), v.maxLength(1000, 'Value must be at most 1000 characters')),
  then_step: v.pipe(v.number(), v.minValue(1, 'Then step is required')),
  else_step: v.pipe(v.number(), v.minValue(1, 'Else step is required'))
})

const agentStepSchema = v.object({
  step_type: v.literal('agent'),
  agent_id: v.pipe(v.string(), v.nonEmpty('Agent is required')),
  task_template: v.pipe(
    v.string(),
    v.nonEmpty('Task template is required'),
    v.maxLength(10000, 'Task must be at most 10000 characters')
  ),
  on_error: v.picklist(['stop', 'skip']),
  // Deep Research step: the step's result is a cited report.
  research: v.optional(v.nullable(v.object({ depth: v.picklist(['quick', 'standard', 'deep']) })))
})

const conditionStepSchema = v.object({
  step_type: v.literal('condition'),
  condition: conditionSchema
})

const parallelBranchSchema = v.object({
  agent_id: v.pipe(v.string(), v.nonEmpty('Agent is required')),
  task_template: v.pipe(
    v.string(),
    v.nonEmpty('Task template is required'),
    v.maxLength(10000, 'Task must be at most 10000 characters')
  )
})

const parallelStepSchema = v.object({
  step_type: v.literal('parallel'),
  on_error: v.picklist(['stop', 'skip']),
  branches: v.pipe(
    v.array(parallelBranchSchema),
    v.minLength(2, 'At least 2 parallel branches required'),
    v.maxLength(5, 'Maximum 5 parallel branches')
  )
})

const approvalStepSchema = v.object({
  step_type: v.literal('approval'),
  approval: v.object({
    message_template: v.pipe(
      v.string(),
      v.nonEmpty('Say what is being approved'),
      v.maxLength(2000, 'Message must be at most 2000 characters')
    ),
    timeout_seconds: v.pipe(v.number(), v.minValue(60), v.maxValue(86400)),
    on_reject_step: v.nullable(v.number())
  })
})

export const pipelineStepSchema = v.variant('step_type', [
  agentStepSchema,
  conditionStepSchema,
  parallelStepSchema,
  approvalStepSchema
])

/** An agent with steps: its name, description and steps. */
export const agentStepsSchema = v.object({
  name: v.pipe(
    v.string(),
    v.nonEmpty('Name is required'),
    v.maxLength(200, 'Name must be at most 200 characters')
  ),
  description: v.pipe(
    v.string(),
    v.maxLength(5000, 'Description must be at most 5000 characters')
  ),
  steps: v.pipe(
    v.array(pipelineStepSchema),
    v.minLength(1, 'At least one step is required'),
    v.maxLength(20, 'Maximum 20 steps allowed')
  ),
  is_public: v.optional(v.boolean(), false)
})

export type AgentStepsData = v.InferOutput<typeof agentStepsSchema>
export type PipelineStepForm = v.InferOutput<typeof pipelineStepSchema>
export type AgentStepForm = v.InferOutput<typeof agentStepSchema>
export type ConditionStepForm = v.InferOutput<typeof conditionStepSchema>
export type ParallelStepForm = v.InferOutput<typeof parallelStepSchema>
export type ApprovalStepForm = v.InferOutput<typeof approvalStepSchema>
