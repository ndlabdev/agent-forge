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
  /** Who invited, by name. */
  invited_by_name: string | null
  expires_at: string
  created_at: string
}

/** An invitation just made or sent again: its link, shown this once (only a hash is kept). */
export interface InvitationSent extends OrgInvitationOut {
  link: string
  /** Whether it went out by email (not when email isn't set up). */
  emailed: boolean
}

/** An invitation to you (GET /orgs/invitations/mine), or opened by its link. */
export interface InvitationForYou {
  id: string
  org_name: string
  role: string
  invited_by_name: string | null
  expires_at: string
  /** Opened by its link: whether it is to your email address (only then can you accept). */
  for_you: boolean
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

/** What deleting the organization ends (GET /orgs/delete-preview, its owner's). */
export interface DeletePreview {
  name: string
  credits: number
  tier: string
  /** A paid plan still billed: deleting cancels it now. */
  subscription_active: boolean
  members: number
  agents: number
  /** Schedules, webhooks and widgets running its agents by themselves. */
  unattended: number
  pending_invitations: number
}

/** What the organization's credits went on (GET /orgs/usage): from its credit transactions. */
export interface OrgUsage {
  days: number
  total: number
  /** Its owner and admins: everyone's; anyone else: their own. */
  everyone: boolean
  balance: number
  by_person: { user_id: string, name: string | null, email: string | null, credits: number, charges: number }[]
  /** agent_id null: not tied to a run (evals, optimizations, older rows). */
  by_agent: { agent_id: string | null, name: string | null, credits: number, charges: number }[]
  by_day: { day: string, credits: number }[]
}
