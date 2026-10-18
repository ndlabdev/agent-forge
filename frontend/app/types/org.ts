import type { AgentShareLevel, OrgRole } from '~/types/role'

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
  /** Only the owner and admins see others' (null otherwise). */
  email: string | null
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
  /** Only to the organization's owner and admins. */
  email: string | null
  name: string | null
  /** Their role in the organization. */
  role: string
  /** How far it is shared with them (backend core/agent_access). */
  level: AgentShareLevel
  /** Who shared it (or last changed how far). */
  shared_by: string | null
  assigned_at: string | null
}

/** Someone of the agent's organization (GET /orgs/agents/:id/assignments). */
export interface AgentOrgMember {
  user_id: string
  role: string
  name: string | null
  /** Only to the organization's owner and admins. */
  email: string | null
}

export interface AgentAssignmentsResponse {
  status: string
  data: AgentAssignmentOut[]
  /** Everyone of the agent's organization — whichever one is selected in the app. */
  members: AgentOrgMember[]
}
