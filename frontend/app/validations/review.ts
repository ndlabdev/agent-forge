import * as v from 'valibot'

// Synced with backend: app/schemas/review.py

export const reviewSchema = v.object({
  rating: v.pipe(
    v.number(),
    v.minValue(1, 'Please select a star rating'),
    v.maxValue(5, 'Rating must be at most 5')
  ),
  comment: v.pipe(
    v.string(),
    v.maxLength(2000, 'Comment must be at most 2000 characters')
  )
})

export type ReviewForm = v.InferOutput<typeof reviewSchema>
