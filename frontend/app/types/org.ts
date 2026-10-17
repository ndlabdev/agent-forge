import type { OrgRole } from '~/types/role'

export interface OrgOut {
  id: string
  name: string
  slug: string
  credits: number
  tier: string
  owner_id: string
  is_active: boolean
  created_at: string
  updated_at: string
  /** Your role in it (GET /orgs/current). */
  role?: string | null
}

export interface OrgMemberOut {
  user_id: string
  email: string
  name: string | null
  role: OrgRole
  joined_at: string | null
}

export interface OrgInvitationOut {
  id: string
  email: string
  role: string
  invited_by: string | null
  expires_at: string
  created_at: string
}

export interface OrgWithRoleOut {
  id: string
  name: string
  slug: string
  credits: number
  tier: string
  owner_id: string
  is_active: boolean
  role: string
  created_at: string
  updated_at: string
}

export interface AgentAssignmentOut {
  user_id: string
  email: string
  name: string | null
  assigned_at: string | null
}
