import * as v from 'valibot'

// Synced with backend: app/schemas/webhook.py

export const webhookCallbackSchema = v.object({
  callback_url: v.pipe(
    v.string(),
    v.nonEmpty('Callback URL is required'),
    v.url('Please enter a valid URL'),
    v.startsWith('https://', 'The URL must use HTTPS'),
    v.maxLength(2048, 'URL must be at most 2,048 characters')
  ),
  callback_secret: v.optional(v.string()),
  events: v.pipe(
    v.array(v.string()),
    v.minLength(1, 'Select at least one event')
  ),
  sources: v.pipe(
    v.array(v.string()),
    v.minLength(1, 'Select at least one kind of run')
  )
})

export type WebhookCallbackForm = v.InferOutput<typeof webhookCallbackSchema>
