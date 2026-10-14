import * as v from 'valibot'

// Synced with backend: app/schemas/schedule.py

// Five fields of digits or names, *, commas, ranges and steps (*/30, MON-FRI). The
// server checks the rest (and that runs are at least 5 minutes apart).
const cronRegex = /^[0-9A-Za-z*,\-/]+(\s+[0-9A-Za-z*,\-/]+){4}$/

export const scheduleSchema = v.object({
  cron_expression: v.pipe(
    v.string(),
    v.nonEmpty('Cron expression is required'),
    v.maxLength(100, 'Cron expression must be at most 100 characters'),
    v.regex(cronRegex, 'Invalid cron expression (e.g. 0 9 * * *)')
  ),
  task_description: v.pipe(
    v.string(),
    v.nonEmpty('Task description is required'),
    v.maxLength(10000, 'Task must be at most 10,000 characters')
  ),
  timezone: v.pipe(
    v.string(),
    v.nonEmpty('Timezone is required'),
    v.maxLength(50)
  )
})

export type ScheduleForm = v.InferOutput<typeof scheduleSchema>
