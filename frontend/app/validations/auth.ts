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

// 2FA schemas — Synced with backend: app/schemas/auth.py
export const twoFactorCodeSchema = v.object({
  code: v.pipe(v.string(), v.nonEmpty('Code is required'), v.length(6, 'Code must be 6 digits'), v.regex(/^\d{6}$/, 'Code must be 6 digits'))
})

export const twoFactorBackupSchema = v.object({
  backup_code: v.pipe(v.string(), v.nonEmpty('Backup code is required'))
})

export const twoFactorPasswordSchema = v.object({
  password: v.pipe(v.string(), v.nonEmpty('Password is required'))
})

export type LoginForm = v.InferOutput<typeof loginSchema>
export type RegisterForm = v.InferOutput<typeof registerSchema>
export type ForgotPasswordForm = v.InferOutput<typeof forgotPasswordSchema>
export type TwoFactorCodeForm = v.InferOutput<typeof twoFactorCodeSchema>
export type TwoFactorBackupForm = v.InferOutput<typeof twoFactorBackupSchema>
export type TwoFactorPasswordForm = v.InferOutput<typeof twoFactorPasswordSchema>
