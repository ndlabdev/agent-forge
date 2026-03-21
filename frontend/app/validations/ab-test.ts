import * as v from 'valibot'
import { AB_TEST_MAX_TASKS, AB_TEST_MAX_VARIANTS, AB_TEST_MIN_VARIANTS } from '~/utils/constants'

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
    v.minLength(AB_TEST_MIN_VARIANTS, `At least ${AB_TEST_MIN_VARIANTS} variants are required`),
    v.maxLength(AB_TEST_MAX_VARIANTS, `Maximum ${AB_TEST_MAX_VARIANTS} variants allowed`)
  ),
  tasks: v.pipe(
    v.array(v.pipe(v.string(), v.maxLength(10000))),
    v.minLength(1, 'At least 1 task is required'),
    v.maxLength(AB_TEST_MAX_TASKS, `Maximum ${AB_TEST_MAX_TASKS} tasks allowed`),
    v.check(
      arr => arr.some(t => t.trim().length > 0),
      'At least 1 non-empty task is required'
    )
  )
})

export type ABTestFormType = v.InferOutput<typeof abTestCreateSchema>
