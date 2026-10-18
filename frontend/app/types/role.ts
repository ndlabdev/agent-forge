export type OrgRole = 'owner' | 'admin' | 'member' | 'viewer'

export type AgentShareLevel = 'use' | 'automate' | 'manage'

/** GET /orgs/roles — the table the server enforces (backend core/permissions). */
export interface RolesData {
  roles: { name: OrgRole, capabilities: string[] }[]
  assignable: OrgRole[]
  levels: { name: AgentShareLevel, capabilities: string[] }[]
}
