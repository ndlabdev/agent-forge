import * as v from 'valibot'

// The name and description of an agent with steps. What makes its steps
// unusable is worked out in utils/pipelineRefs.ts (problemsOf) and shown at
// the step it concerns; the server checks the same things again.
export const agentStepsSchema = v.object({
  name: v.pipe(
    v.string(),
    v.nonEmpty('Name is required'),
    v.maxLength(200, 'Name must be at most 200 characters')
  ),
  description: v.pipe(
    v.string(),
    v.maxLength(5000, 'Description must be at most 5000 characters')
  )
})
