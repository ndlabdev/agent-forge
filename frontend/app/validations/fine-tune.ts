import * as v from 'valibot'
import {
  FINE_TUNE_MIN_EPOCHS, FINE_TUNE_MAX_EPOCHS
} from '~/utils/constants'

// Synced with backend: app/schemas/fine_tune.py

export const datasetCreateSchema = v.object({
  name: v.pipe(
    v.string(),
    v.nonEmpty('Name is required'),
    v.trim(),
    v.nonEmpty('Name cannot be only whitespace'),
    v.maxLength(200, 'Name must be at most 200 characters')
  )
})

export type DatasetCreateForm = v.InferOutput<typeof datasetCreateSchema>

export const fineTuneJobCreateSchema = v.object({
  dataset_id: v.pipe(
    v.string(),
    v.nonEmpty('Dataset is required'),
    v.maxLength(50, 'Dataset ID must be at most 50 characters')
  ),
  base_model: v.pipe(
    v.string(),
    v.nonEmpty('Base model is required')
  ),
  epochs: v.pipe(
    v.number(),
    v.integer('Epochs must be a whole number'),
    v.minValue(FINE_TUNE_MIN_EPOCHS, `Must be at least ${FINE_TUNE_MIN_EPOCHS}`),
    v.maxValue(FINE_TUNE_MAX_EPOCHS, `Must be at most ${FINE_TUNE_MAX_EPOCHS}`)
  )
})

export type FineTuneJobCreateForm = v.InferOutput<typeof fineTuneJobCreateSchema>
