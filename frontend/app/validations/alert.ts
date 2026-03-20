import * as v from 'valibot'

// Synced with backend: app/schemas/alert_rule.py

export const alertRuleSchema = v.object({
  name: v.pipe(
    v.string(),
    v.nonEmpty('Name is required'),
    v.trim(),
    v.minLength(2, 'Name must be at least 2 characters'),
    v.maxLength(200, 'Name must be at most 200 characters')
  ),
  agent_id: v.nullable(v.string()),
  metric: v.picklist(
    ['error_rate', 'consecutive_failures', 'cost_per_day', 'avg_duration', 'run_count'],
    'Invalid metric'
  ),
  operator: v.picklist(
    ['gt', 'gte', 'lt', 'lte'],
    'Invalid operator'
  ),
  threshold: v.pipe(
    v.number(),
    v.minValue(Number.MIN_VALUE, 'Threshold must be greater than 0')
  ),
  window_minutes: v.pipe(
    v.number(),
    v.integer('Must be a whole number'),
    v.minValue(5, 'Minimum 5 minutes'),
    v.maxValue(1440, 'Maximum 24 hours')
  ),
  cooldown_minutes: v.pipe(
    v.number(),
    v.integer('Must be a whole number'),
    v.minValue(5, 'Minimum 5 minutes'),
    v.maxValue(1440, 'Maximum 24 hours')
  ),
  channel_in_app: v.boolean(),
  channel_email: v.boolean()
})

export type AlertRuleForm = v.InferOutput<typeof alertRuleSchema>
