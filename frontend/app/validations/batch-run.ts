import * as v from 'valibot'

// Synced with backend: app/schemas/batch_run.py

export const batchRunSchema = v.object({
  tasks: v.pipe(
    v.string(),
    v.nonEmpty('At least one task is required')
  ),
  concurrency: v.pipe(
    v.number(),
    v.minValue(1, 'Must be at least 1'),
    v.maxValue(10, 'Must be at most 10')
  )
})

export type BatchRunForm = v.InferOutput<typeof batchRunSchema>
