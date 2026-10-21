import * as v from 'valibot'

// Synced with backend: app/schemas/user.py

export const profileSchema = v.object({
  name: v.pipe(
    v.string(),
    v.trim(),
    v.maxLength(100, 'Name must be at most 100 characters')
  ),
  public_name: v.pipe(
    v.string(),
    v.trim(),
    v.maxLength(60, 'At most 60 characters')
  )
})

export const changePasswordSchema = v.pipe(
  v.object({
    current_password: v.pipe(v.string(), v.nonEmpty('Current password is required')),
    new_password: v.pipe(v.string(), v.minLength(8, 'Password must be at least 8 characters'), v.maxLength(128, 'Password must be at most 128 characters')),
    confirm_password: v.pipe(v.string(), v.nonEmpty('Please confirm your new password'))
  }),
  v.forward(
    v.check(input => input.new_password === input.confirm_password, 'Passwords do not match'),
    ['confirm_password']
  )
)

export type ProfileForm = v.InferOutput<typeof profileSchema>
export type ChangePasswordForm = v.InferOutput<typeof changePasswordSchema>
