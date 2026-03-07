import * as v from 'valibot'

// Synced with backend: app/schemas/auth.py

export const loginSchema = v.object({
  email: v.pipe(v.string(), v.nonEmpty('Email is required'), v.email('Invalid email')),
  password: v.pipe(v.string(), v.nonEmpty('Password is required'))
})

export const registerSchema = v.object({
  name: v.optional(v.pipe(v.string(), v.trim())),
  email: v.pipe(v.string(), v.nonEmpty('Email is required'), v.email('Invalid email')),
  password: v.pipe(v.string(), v.minLength(8, 'Password must be at least 8 characters'))
})

export const forgotPasswordSchema = v.object({
  email: v.pipe(v.string(), v.nonEmpty('Email is required'), v.email('Invalid email'))
})

export type LoginForm = v.InferOutput<typeof loginSchema>
export type RegisterForm = v.InferOutput<typeof registerSchema>
export type ForgotPasswordForm = v.InferOutput<typeof forgotPasswordSchema>
