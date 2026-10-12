import * as v from 'valibot'

// Synced with backend: app/schemas/agent.py

export const agentSchema = v.object({
  name: v.pipe(
    v.string(),
    v.nonEmpty('Name is required'),
    v.trim(),
    v.nonEmpty('Name cannot be only whitespace'),
    v.maxLength(200, 'Name must be at most 200 characters')
  ),
  description: v.pipe(
    v.string(),
    v.maxLength(5000, 'Description must be at most 5000 characters')
  ),
  system_prompt: v.pipe(
    v.string(),
    v.nonEmpty('System prompt is required'),
    v.maxLength(50000, 'System prompt must be at most 50000 characters')
  ),
  model_preference: v.string(),
  tools: v.pipe(v.array(v.string()), v.maxLength(20, 'An agent can have up to 20 tools')),
  max_steps: v.pipe(
    v.number(),
    v.minValue(1, 'Must be at least 1'),
    v.maxValue(50, 'Must be at most 50')
  ),
  max_budget: v.pipe(
    v.number(),
    v.minValue(0.01, 'Must be at least 0.01'),
    v.maxValue(10, 'Must be at most 10')
  ),
  is_public: v.boolean(),
  org_agent: v.boolean()
})

export type AgentForm = v.InferOutput<typeof agentSchema>
