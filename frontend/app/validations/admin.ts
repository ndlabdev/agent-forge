import * as v from 'valibot'

// Synced with backend: app/schemas/admin.py — CreditAdjustment

export const creditAdjustmentSchema = v.object({
  target_type: v.picklist(['user', 'org'], 'Select a target type'),
  target_id: v.pipe(
    v.string(),
    v.nonEmpty('ID is required'),
    v.maxLength(200, 'ID must be at most 200 characters')
  ),
  amount: v.pipe(
    v.number('Amount must be a number'),
    v.notValue(0, 'Amount cannot be zero')
  ),
  reason: v.pipe(
    v.string(),
    v.nonEmpty('Reason is required'),
    v.minLength(3, 'Reason must be at least 3 characters'),
    v.maxLength(500, 'Reason must be at most 500 characters')
  )
})

export type CreditAdjustmentForm = v.InferOutput<typeof creditAdjustmentSchema>
