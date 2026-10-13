import * as v from 'valibot'

// Synced with backend: app/schemas/approval.py ApprovalConfigUpdate

export const approvalConfigSchema = v.object({
  enabled: v.boolean(),
  tools: v.pipe(
    v.array(v.string()),
    v.maxLength(50, 'Maximum 50 tools')
  ),
  timeout_seconds: v.pipe(
    v.number(),
    v.minValue(60, 'Minimum 1 minute'),
    v.maxValue(86400, 'Maximum 24 hours')
  )
})

export type ApprovalConfigForm = v.InferOutput<typeof approvalConfigSchema>
