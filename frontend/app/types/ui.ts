import type { DropdownMenuItem } from '@nuxt/ui'
import type { PlatformKeyScope } from '~/types/platform-key'

export type BadgeColor = 'primary' | 'secondary' | 'success' | 'info' | 'warning' | 'error' | 'neutral'

export interface ChipMenuItem extends DropdownMenuItem {
  chip?: string
}

// ── Stats (dashboard / admin) ───────────────────────────────

export type DashboardStatColor = 'amber' | 'blue' | 'green' | 'violet'

export type AdminStatColor = 'blue' | 'green' | 'amber' | 'violet' | 'rose' | 'cyan'

export interface DashboardStatItem {
  label: string
  value: string | number
  icon: string
  color: DashboardStatColor
  change?: number | null
}

export interface AdminStatItem {
  label: string
  value: string
  icon: string
  color: AdminStatColor
  change: number | null
  suffix?: string
}

// ── Select ─────────────────────────────────────────────────

export interface SelectOption {
  label: string
  value: string
}

// ── Filter ──────────────────────────────────────────────────

export interface StatusOption {
  label: string
  value: string | undefined
  count: number
}

// ── 2FA ─────────────────────────────────────────────────────

export type TwoFactorStep = 'password' | 'scan' | 'verify' | 'backup'

// ── Admin charts ────────────────────────────────────────────

export type GrowthTabKey = 'users' | 'runs' | 'agents'

// ── Developer docs ──────────────────────────────────────────

export interface EndpointDef {
  method: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE' | 'WebSocket'
  path: string
  // Free-form so we can document JWT-only endpoints (no platform scope) and
  // WebSocket connects whose auth flow is described in the description.
  scope: PlatformKeyScope | string
  description: string
  requestBody?: string
  responseBody: string
}
