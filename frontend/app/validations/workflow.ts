import * as v from 'valibot'

export const workflowStepSchema = v.object({
  agent_id: v.pipe(v.string(), v.nonEmpty('Agent is required')),
  task_template: v.pipe(
    v.string(),
    v.nonEmpty('Task template is required'),
    v.maxLength(10000, 'Task must be at most 10000 characters')
  ),
  on_error: v.picklist(['stop', 'skip'])
})

export const workflowSchema = v.object({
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
    v.array(workflowStepSchema),
    v.minLength(1, 'At least one step is required'),
    v.maxLength(20, 'Maximum 20 steps allowed')
  )
})

export type WorkflowForm = v.InferOutput<typeof workflowSchema>
export type WorkflowStepForm = v.InferOutput<typeof workflowStepSchema>
