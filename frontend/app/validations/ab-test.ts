import * as v from 'valibot'

const variantSchema = v.object({
  _key: v.number(),
  name: v.pipe(v.string(), v.nonEmpty('Variant name is required'), v.maxLength(100)),
  system_prompt: v.optional(v.pipe(v.string(), v.maxLength(50000)), ''),
  model: v.optional(v.pipe(v.string(), v.maxLength(100)), '')
})

export const abTestCreateSchema = v.object({
  name: v.pipe(v.string(), v.nonEmpty('Test name is required'), v.maxLength(200)),
  description: v.optional(v.pipe(v.string(), v.maxLength(2000)), ''),
  variants: v.pipe(
    v.array(variantSchema),
    v.minLength(2, 'At least 2 variants are required'),
    v.maxLength(5, 'Maximum 5 variants allowed')
  ),
  tasks: v.pipe(
    v.array(v.pipe(v.string(), v.nonEmpty('Task cannot be empty'), v.maxLength(10000))),
    v.minLength(1, 'At least 1 task is required'),
    v.maxLength(20, 'Maximum 20 tasks allowed')
  )
})

export type ABTestFormType = v.InferOutput<typeof abTestCreateSchema>
